"""Local web workbench. Run with python -m course_builder.web."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from threading import RLock
import uuid
import zipfile
import tempfile

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from landppt.eduslide.course_builder.web_models import Generation, SplitOptions, CourseUnit, Provider
from pydantic import SecretStr
from landppt.eduslide.course_builder.web_sources import inspect_pdf, split_document
from landppt.eduslide.course_builder.web_generation import plan, speech
from landppt.eduslide.course_builder.presentation import build_ppt, write_lesson_json
from landppt.eduslide.course_builder.media import compose_video
from landppt.eduslide.course_builder.web_mineru import import_mineru, mineru_command, log_tail
from landppt.eduslide.course_builder.catalog import TEMPLATES, VOICES
from landppt.eduslide.course_builder.figures import collect_figures

ROOT = Path(os.getenv('COURSE_WEB_ROOT', Path.cwd() / 'outputs' / 'web')).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
load_dotenv()
app = FastAPI(title='教材工坊', docs_url='/api/docs')
pool = ThreadPoolExecutor(max_workers=1)
lock = RLock()
active = set()
parsing = set()
parse_pool = ThreadPoolExecutor(max_workers=1)
STATIC = Path(__file__).with_name('static')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def project_path(project_id):
    if not re.fullmatch(r'[a-f0-9]{32}', project_id):
        raise HTTPException(404, '找不到项目')
    path = ROOT / project_id
    if not (path / 'project.json').is_file():
        raise HTTPException(404, '找不到项目')
    return path


@app.middleware('http')
async def local_only(request: Request, call_next):
    host = request.url.hostname
    if host not in ('localhost', '127.0.0.1', 'testserver'):
        return JSONResponse({'detail': '此工作台仅供本机使用'}, 403)
    origin = request.headers.get('origin')
    if origin and origin != str(request.base_url).rstrip('/'):
        return JSONResponse({'detail': '不允许跨站访问'}, 403)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@app.get('/')
def index():
    return FileResponse(STATIC / 'index.html')


@app.get('/api/config')
def config():
    return {'llm_url': os.getenv('COURSE_LLM_URL', 'https://cc-vibe.com/v1'), 'llm_model': os.getenv('COURSE_LLM_MODEL', 'claude-opus-4-8'), 'llm_protocol': os.getenv('COURSE_LLM_PROTOCOL', 'openai'), 'llm_key_saved': bool(os.getenv('COURSE_LLM_KEY')), 'tts_key_saved': bool(os.getenv('MIMO_API_KEY'))}


@app.get('/api/creation-options')
def creation_options():
    return {'templates':TEMPLATES,'voices':VOICES}


@app.post('/api/voice-preview')
def voice_preview(provider: 'Provider'):
    if provider.protocol not in ('mimo','openai'):raise HTTPException(400,'请选择 Mimo 或 OpenAI 语音协议')
    if not provider.api_key.get_secret_value() and provider.base_url=='https://api.xiaomimimo.com/v1':
        provider.api_key=SecretStr(os.getenv('MIMO_API_KEY',''))
    if not provider.api_key.get_secret_value():raise HTTPException(400,'请先填写 TTS 密钥')
    try:
        with tempfile.TemporaryDirectory(prefix='course-voice-') as directory:
            output=Path(directory)/'preview.wav'
            speech('一个好的解释，不只是给出答案，还要说明为什么。接下来，我们用教材中的例子把这个问题讲清楚。',output,provider)
            return Response(output.read_bytes(),media_type='audio/wav',headers={'Cache-Control':'no-store'})
    except Exception:
        raise HTTPException(502,'试听失败，请检查 TTS 地址、模型、音色和密钥。')


@app.get('/api/projects')
def projects():
    result = []
    with lock:
        for path in ROOT.glob('*/project.json'):
            try:
                value = read(path)
                result.append({key: value[key] for key in ('id', 'name', 'page_count', 'created')})
            except (OSError, ValueError, KeyError):
                continue
    return sorted(result, key=lambda p: p['created'], reverse=True)


@app.post('/api/projects')
def upload(file: UploadFile = File(...), parser: str = Form('fast')):
    if parser not in ('fast', 'mineru'):
        raise HTTPException(400, '解析方式无效')
    if parser == 'mineru' and not mineru_command():
        raise HTTPException(400, '尚未配置 MinerU，请设置本机 MINERU_COMMAND。')
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        raise HTTPException(400, '请上传 PDF 教材')
    project_id = uuid.uuid4().hex
    folder = ROOT / project_id
    folder.mkdir()
    path = folder / 'source.pdf'
    try:
        size = 0
        with path.open('wb') as output:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > 150 * 1024 * 1024:
                    raise ValueError('PDF 不能超过 150 MB')
                output.write(chunk)
        doc = inspect_pdf(path)
    except Exception as error:
        path.unlink(missing_ok=True)
        folder.rmdir()
        raise HTTPException(400, str(error) if isinstance(error, ValueError) else '无法解析 PDF，请检查文件是否损坏。') from None
    value = dict(doc, id=project_id, name=Path(file.filename).name, created=datetime.now(timezone.utc).isoformat(), units=[], jobs=[])
    save(folder / 'project.json', value)
    if parser == 'mineru':
        start_parse(project_id)
        value = read(folder / 'project.json')
    return public_project(value)


def public_project(value):
    return {key: val for key, val in value.items() if key != 'pages'}


@app.get('/api/projects/{project_id}')
def get_project(project_id: str):
    with lock:
        path = project_path(project_id) / 'project.json'
        value = read(path)
        if value.get('parse', {}).get('status') in ('queued', 'running') and project_id not in parsing:
            value['parse'] = {'status': 'interrupted', 'message': '服务重启中断了解析，请点击重新使用 MinerU 解析。'}
            save(path, value)
        if value.get('parse'):
            value['parse']['log'] = log_tail(path.parent)
    return public_project(value)


@app.post('/api/projects/{project_id}/parse')
def start_parse(project_id: str):
    folder = project_path(project_id)
    if not mineru_command():
        raise HTTPException(400, '未配置 MinerU，请设置本机 MINERU_COMMAND。')
    with lock:
        if project_id in parsing or project_id in active:
            raise HTTPException(409, '当前教材正在解析或生成，请等待任务结束。')
        value = read(folder / 'project.json')
        value['parse'] = {'status': 'queued', 'message': 'MinerU 已排队，等待 CPU 解析'}
        save(folder / 'project.json', value)
        parsing.add(project_id)
    parse_pool.submit(parse_worker, project_id, folder)
    return value['parse']


def parse_worker(project_id, folder):
    path = folder / 'project.json'
    try:
        with lock:
            value = read(path)
            value['parse'] = {'status': 'running', 'message': 'MinerU 正在进行版面识别、OCR 和公式解析（CPU），大教材可能需要较长时间。'}
            save(path, value)
        parsed = import_mineru(folder / 'source.pdf', folder, value)
        with lock:
            value = read(path)
            value.update(parsed)
            value['parse'] = {'status': 'completed', 'message': 'MinerU 解析完成，原文与章节已更新；已有课次设置保留，请检查页码。'}
            save(path, value)
    except Exception as error:
        message = str(error) if isinstance(error, ValueError) else 'MinerU 解析失败，请查看下方解析日志并检查本地模型；可重试解析。'
        with lock:
            value = read(path)
            value['parse'] = {'status': 'failed', 'message': message[:500]}
            save(path, value)
    finally:
        with lock:
            parsing.discard(project_id)


@app.post('/api/projects/{project_id}/split')
def split(project_id: str, options: SplitOptions):
    path = project_path(project_id) / 'project.json'
    with lock:
        value = read(path)
        if project_id in parsing:
            raise HTTPException(409, '请等待 MinerU 解析完成后再划分课次。')
        try:
            value['units'] = split_document(value, options)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        save(path, value)
    return value['units']


@app.get('/api/projects/{project_id}/page/{number}')
def page(project_id: str, number: int):
    value = read(project_path(project_id) / 'project.json')
    if not 1 <= number <= value['page_count']:
        raise HTTPException(404, '页码不存在')
    return {'text': value['pages'][number - 1]}


@app.put('/api/projects/{project_id}/units')
def save_units(project_id: str, units: list[CourseUnit]):
    path = project_path(project_id) / 'project.json'
    with lock:
        value = read(path)
        if not 1 <= len(units) <= 300 or any(u.start > u.end or u.end > value['page_count'] or u.slide_count == 1 for u in units):
            raise HTTPException(400, '请检查课次数量、起止页码和 PPT 页数（0 或 2–80）。')
        value['units'] = [u.model_dump() for u in units]
        save(path, value)
    return value['units']


@app.post('/api/projects/{project_id}/generate')
def generate(project_id: str, body: Generation):
    folder = project_path(project_id)
    if any(u.slide_count == 1 for u in body.units):
        raise HTTPException(400, 'PPT 页数应为 0（自适应）或 2–80 页。')
    # Inherit local credentials only for the corresponding configured provider.
    if not body.llm.api_key.get_secret_value() and body.llm.base_url == os.getenv('COURSE_LLM_URL', 'https://cc-vibe.com/v1').rstrip('/'):
        body.llm.api_key = SecretStr(os.getenv('COURSE_LLM_KEY', ''))
    if not body.tts.api_key.get_secret_value() and body.tts.base_url == 'https://api.xiaomimimo.com/v1':
        body.tts.api_key = SecretStr(os.getenv('MIMO_API_KEY', ''))
    # Revalidate assignments to restore SecretStr values.
    body = Generation.model_validate(body.model_dump())
    if not body.draft and not body.llm.api_key.get_secret_value():
        raise HTTPException(400, '请填写通用大模型 API Key')
    if body.video and not body.tts.api_key.get_secret_value():
        raise HTTPException(400, '请填写 TTS API Key')
    if body.video and body.tts.protocol == 'anthropic':
        raise HTTPException(400, 'TTS 请选择 Mimo 或 OpenAI 语音协议')
    with lock:
        project = read(folder / 'project.json')
        if project_id in parsing:
            raise HTTPException(409, '请等待 MinerU 解析完成后再生成课程。')
        for unit in body.units:
            if unit.start > unit.end or unit.end > project['page_count']:
                raise HTTPException(400, f'《{unit.title}》页码范围不正确')
            if len(''.join(project['pages'][unit.start - 1:unit.end]).strip()) < 50:
                raise HTTPException(400, f'《{unit.title}》没有足够可提取文字，请先进行 OCR。')
        if project_id in active:
            raise HTTPException(409, '这个教材还有任务运行中，请等待完成或取消。')
        job_id = uuid.uuid4().hex
        work = folder / job_id
        work.mkdir()
        state = {'id': job_id, 'project_id': project_id, 'status': 'queued', 'message': '等待生成', 'done': 0, 'total': len(body.units), 'cancel_requested': False, 'results': [], 'units': [u.model_dump() for u in body.units], 'options': {'template':body.template,'subtitles':body.subtitles,'teaching_style':body.teaching_style,'voice':body.tts.voice,'use_figures':body.use_figures}}
        save(work / 'job.json', state)
        project['jobs'].append(job_id)
        save(folder / 'project.json', project)
        active.add(project_id)
    pool.submit(worker, project, body, work)
    return state


def worker(project, body, work):
    state_path = work / 'job.json'
    def update(**fields):
        with lock:
            state = read(state_path)
            state.update(fields)
            save(state_path, state)
    def progress(message):
        with lock:
            if read(state_path)['cancel_requested']:
                raise InterruptedError()
        update(message=message)
    results = []
    try:
        update(status='running')
        for i, unit in enumerate(body.units):
            lesson_dir = work / f'lesson-{i + 1:03}'
            lesson_dir.mkdir()
            progress(f'第 {i + 1} 课：准备教材')
            source = '\n\n'.join(f'[教材第 {p + 1} 页]\n{project["pages"][p]}' for p in range(unit.start - 1, unit.end))
            figures=collect_figures(ROOT/project['id'],unit.start,unit.end,lesson_dir/'figures',work) if body.use_figures else []
            lesson = plan(unit, source, body.llm, body.draft, lambda msg: progress(f'第 {i + 1} 课：{msg}'),teaching_style=body.teaching_style,figures=figures,review=True,outline_checkpoint=lambda pages: save(lesson_dir / 'outline.json', pages))
            write_lesson_json(lesson, lesson_dir / 'lesson.json')
            (lesson_dir / 'script.txt').write_text('\n\n'.join(f'{s.title}\n{s.narration}' for s in lesson.slides), encoding='utf-8')
            progress(f'第 {i + 1} 课：渲染 PPT 与画面')
            images = build_ppt(lesson, lesson_dir / 'lesson.pptx', work, lesson_dir / 'slides',template=body.template)
            duration = 0
            captions=[]
            if body.video:
                audios = []
                for n, slide in enumerate(lesson.slides):
                    progress(f'第 {i + 1} 课：配音 {n + 1}/{len(lesson.slides)}')
                    audio = lesson_dir / f'audio-{n + 1:03}.wav'
                    cues=[] if body.subtitles else None
                    seconds=speech(slide.narration, audio, body.tts,cues=cues,progress=lambda msg:progress(f'第 {i+1} 课，第 {n+1} 页：{msg}'))
                    if cues is not None:captions.extend(dict(c,start=c['start']+duration,end=c['end']+duration) for c in cues)
                    duration += seconds
                    audios.append(audio)
                progress(f'第 {i + 1} 课：合成视频')
                compose_video(images, audios, lesson_dir / 'lesson.mp4', lesson_dir,cues=captions if body.subtitles else None)
            base = f'/api/projects/{project["id"]}/jobs/{work.name}/files/{lesson_dir.name}'
            result = {'title': unit.title, 'slides': len(lesson.slides), 'seconds': round(duration, 1), 'target_minutes': unit.minutes, 'pptx': base + '/lesson.pptx', 'script': base + '/script.txt', 'plan': base + '/lesson.json', 'video': base + '/lesson.mp4' if body.video else '', 'preview': base + '/slides/slide-01.png', 'draft': body.draft}
            result.update(template=body.template,voice=body.tts.voice,figure_count=sum(bool(s.image) for s in lesson.slides),subtitles=base+'/subtitles.srt' if body.video and body.subtitles else '')
            if duration and unit.minutes and abs(duration / 60 - unit.minutes) > unit.minutes * .15:
                result['warning'] = '实际时长偏离目标超过 15%，可调整讲稿要求或 PPT 页数后单课重生成。'
            results.append(result)
            update(done=i + 1, results=results)
        progress('打包课程文件')
        with zipfile.ZipFile(work / 'course.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
            for path in work.glob('lesson-*/**/*'):
                if path.is_file() and (path.name in ('lesson.pptx', 'lesson.mp4', 'script.txt', 'lesson.json','subtitles.srt','subtitles.ass') or path.parent.name=='figures'):
                    archive.write(path, path.relative_to(work).as_posix())
        update(status='completed', message='课程文件已生成', archive=f'/api/projects/{project["id"]}/jobs/{work.name}/files/course.zip')
    except InterruptedError:
        update(status='cancelled', message='已取消，已完成课件仍可下载')
    except Exception as error:
        message = str(error)
        for provider in (body.llm, body.tts):
            key = provider.api_key.get_secret_value()
            if key:
                message = message.replace(key, '[已隐藏]')
        message = re.sub(r'sk-[A-Za-z0-9_-]+', '[已隐藏]', message)
        update(status='failed', message=message[:500] or '生成失败，请检查模型配置后重试。')
    finally:
        with lock:
            active.discard(project['id'])


def job_path(project_id, job_id):
    folder = project_path(project_id)
    if not re.fullmatch(r'[a-f0-9]{32}', job_id) or not (folder / job_id / 'job.json').is_file():
        raise HTTPException(404, '任务不存在')
    return folder / job_id


@app.get('/api/projects/{project_id}/jobs/{job_id}')
def job(project_id: str, job_id: str):
    path = job_path(project_id, job_id) / 'job.json'
    with lock:
        value = read(path)
        if value['status'] in ('queued', 'running') and project_id not in active:
            value.update(status='interrupted', message='服务重启中断了任务，请重新生成；已完成结果仍可下载。')
            save(path, value)
    return value


@app.post('/api/projects/{project_id}/jobs/{job_id}/cancel')
def cancel(project_id: str, job_id: str):
    path = job_path(project_id, job_id) / 'job.json'
    with lock:
        value = read(path)
        value['cancel_requested'] = True
        save(path, value)
    return {'message': '将在当前模型请求或渲染步骤完成后取消'}


@app.get('/api/projects/{project_id}/jobs/{job_id}/files/{name:path}')
def artifact(project_id: str, job_id: str, name: str, request: Request):
    root = job_path(project_id, job_id)
    path = (root / name).resolve()
    allowed = re.fullmatch(r'(?:course\.zip|lesson-\d{3}/(?:lesson\.(?:pptx|mp4|json)|script\.txt|subtitles\.(?:srt|ass)|slides/slide-\d+\.png))', name)
    if not allowed or not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, '文件不存在')
    byte_range = request.headers.get('range')
    if byte_range and path.suffix == '.mp4':
        size = path.stat().st_size
        match = re.fullmatch(r'bytes=(\d*)-(\d*)', byte_range)
        if not match or not any(match.groups()):
            return Response(status_code=416, headers={'Content-Range': f'bytes */{size}'})
        first, last = match.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(int(last), size - 1) if first and last else size - 1
        if start >= size or start > end:
            return Response(status_code=416, headers={'Content-Range': f'bytes */{size}'})
        def chunks():
            with path.open('rb') as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk
        return StreamingResponse(chunks(), status_code=206, media_type='video/mp4', headers={'Accept-Ranges': 'bytes', 'Content-Range': f'bytes {start}-{end}/{size}', 'Content-Length': str(end - start + 1)})
    return FileResponse(path, filename=path.name if path.suffix in ('.zip', '.pptx', '.txt', '.json','.srt','.ass') else None)


app.mount('/static', StaticFiles(directory=STATIC), name='static')

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=int(os.getenv('PORT', '8765')))
