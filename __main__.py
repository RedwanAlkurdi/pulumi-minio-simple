import pulumi
from pulumi_minio import Provider, S3Bucket, IlmPolicy, S3BucketVersioning, IamUser, IamPolicy, IamUserPolicyAttachment, IamServiceAccount
import json

config = pulumi.Config()
minio_server = config.require('minio_server')
minio_user = config.require('minio_user')
minio_password = config.require('minio_password')
bucket_name = config.require('bucket_name')

provider = Provider(
    'minio',
    minio_server=minio_server,
    minio_user=minio_user,
    minio_password=minio_password,
    minio_ssl=True,
)

bucket = S3Bucket(f'{bucket_name}-bucket', bucket=bucket_name, opts=pulumi.ResourceOptions(provider=provider))

# Enable versioning so non-current versions exist
versioning = S3BucketVersioning(
    f'{bucket_name}-versioning',
    bucket=bucket.bucket,
    versioning_configuration={
        "status": "Enabled",
    },
    opts=pulumi.ResourceOptions(provider=provider),
)

# ILM policy: expire non-current (old) versions after 3 days
ilm = IlmPolicy(
    f'{bucket_name}-ilm',
    bucket=bucket.bucket,
    rules=[
        {
            "id": f"{bucket_name}-expire-noncurrent-3d",
            "noncurrent_version_expiration_days": 3,
        }
    ],
    opts=pulumi.ResourceOptions(provider=provider, depends_on=[versioning]),
)

# IAM: user, policy for this bucket, and service account (access key)
user = IamUser(f'{bucket_name}-user', name=f'{bucket_name}-user', opts=pulumi.ResourceOptions(provider=provider))

policy_document = bucket.bucket.apply(lambda b: json.dumps({
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": ["s3:*"],
            "Resource": [
                f"arn:aws:s3:::{b}",
                f"arn:aws:s3:::{b}/*",
            ],
        }
    ],
}))

policy = IamPolicy(f'{bucket_name}-policy', name=f'{bucket_name}-policy', policy=policy_document, opts=pulumi.ResourceOptions(provider=provider))

attachment = IamUserPolicyAttachment(f'{bucket_name}-policy-attach', user_name=user.name, policy_name=policy.name, opts=pulumi.ResourceOptions(provider=provider))

svc = IamServiceAccount(f'{bucket_name}-sa', target_user=user.name, opts=pulumi.ResourceOptions(provider=provider, depends_on=[attachment]))

pulumi.export('bucket_name', bucket.bucket)
pulumi.export('ilm_rules', ilm.rules)
pulumi.export('access_key', svc.access_key)
pulumi.export('secret_key', svc.secret_key)
