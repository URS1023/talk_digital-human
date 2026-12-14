"""One PCM timeline for all slides, with optional burned-in captions."""
import subprocess
import wave
from pathlib import Path
from landppt.eduslide.course_builder.subtitles import write_subtitles


def render_video(slides,audios,output,work,cues=None):
    from landppt.eduslide.course_builder.media import ffmpeg_executable
    if not slides or len(slides)!=len(audios):raise ValueError('Slide/audio count mismatch')
    work=work.resolve();output=output.resolve();durations=[];params=None
    combined=work/'combined.wav';manifest=work/'frames.ffconcat'
    try:
        with wave.open(str(combined),'wb') as target:
            for path in audios:
                with wave.open(str(path),'rb') as source:
                    current=(source.getnchannels(),source.getsampwidth(),source.getframerate())
                    if params is None:
                        params=current;target.setnchannels(params[0]);target.setsampwidth(params[1]);target.setframerate(params[2])
                    elif current!=params:raise ValueError('各页音频格式不一致，请检查 TTS 服务。')
                    durations.append(source.getnframes()/source.getframerate())
                    while data:=source.readframes(65536):target.writeframes(data)
        def quote(path):return "'"+path.resolve().as_posix().replace("'", "'\\''")+"'"
        lines=['ffconcat version 1.0']
        for path,duration in zip(slides,durations):lines += ['file '+quote(path),f'duration {duration:.9f}']
        lines.append('file '+quote(slides[-1]))
        manifest.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        filters='scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2'
        if cues is not None:
            write_subtitles(cues,work/'subtitles.srt',work/'subtitles.ass')
            filters+=',subtitles=filename=subtitles.ass'
        subprocess.run([ffmpeg_executable(),'-loglevel','error','-y','-f','concat','-safe','0','-i',str(manifest),'-i',str(combined),'-vf',filters,'-r','25','-t',f'{sum(durations):.9f}','-c:v','libx264','-preset','fast','-tune','stillimage','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(output)],cwd=work,check=True)
    finally:
        combined.unlink(missing_ok=True);manifest.unlink(missing_ok=True)
