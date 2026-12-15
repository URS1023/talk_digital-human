"""Shared managed-provider credentials explicitly activated by an administrator.

Keep the existing encrypted credential storage. A system row records which
credential was published. Old private rows never become active by inference.
"""
from sqlalchemy import String, cast, select

from ...database.models import ManagedAIProvider, UserAIProviderConfig, UserConfig
from ..managed_provider_service import PREFIX, runtime_config

BINDING_PREFIX = "managed_provider_owner:"


def system_credentials():
    return select(UserAIProviderConfig).join(
        UserConfig,
        (UserConfig.user_id.is_(None))
        & (UserConfig.config_key == BINDING_PREFIX + UserAIProviderConfig.provider_id)
        & (UserConfig.config_value == cast(UserAIProviderConfig.user_id, String)),
    )


async def system_owner(session, provider_id):
    credential = await session.scalar(
        system_credentials().where(UserAIProviderConfig.provider_id == provider_id)
    )
    return credential.user_id if credential else None


async def resolve_system_provider(name: str):
    from ...database.database import AsyncSessionLocal

    provider_id = name.removeprefix(PREFIX)
    async with AsyncSessionLocal() as session:
        provider = await session.get(ManagedAIProvider, provider_id)
        credential = await session.scalar(
            system_credentials().where(UserAIProviderConfig.provider_id == provider_id)
        )
        return runtime_config(provider, credential)


def resolve_system_provider_sync(name: str):
    from ...database.database import SessionLocal

    provider_id = name.removeprefix(PREFIX)
    with SessionLocal() as session:
        provider = session.get(ManagedAIProvider, provider_id)
        credential = session.scalar(
            system_credentials().where(UserAIProviderConfig.provider_id == provider_id)
        )
        return runtime_config(provider, credential)
