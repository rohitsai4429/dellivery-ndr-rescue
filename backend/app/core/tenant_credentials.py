import hmac

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.credentials import decrypt_credential, tenant_fingerprint
from app.models.entities import TenantTMSCredential


async def get_provisioned_tms_credential(
    db: AsyncSession, tenant_id: str
) -> str | None:
    record = await db.get(TenantTMSCredential, tenant_id)
    if record is None or record.status != "provisioned" or not record.encrypted_api_key:
        return None
    return decrypt_credential(record.encrypted_api_key)


async def tms_credential_belongs_to_tenant(
    db: AsyncSession, tenant_id: str, credential: str
) -> bool:
    record = await db.get(TenantTMSCredential, tenant_id)
    if record is not None and record.status == "provisioned":
        if not record.encrypted_api_key:
            return False
        stored_credential = decrypt_credential(record.encrypted_api_key)
        return hmac.compare_digest(stored_credential, credential)
    return tenant_fingerprint(credential) == tenant_id
