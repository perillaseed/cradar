#!/usr/bin/env python3
"""上传 cradar-pack / 瓦片清单到 R2(兼容 S3) CDN，并写 latest 指针。
绑定 DR-23（pack 不进 git，运行时从 CDN 下载）。需要 boto3 与 R2_* 环境变量。
"""
import json
import os
import sys

import boto3

bucket = os.environ['R2_BUCKET']
sv = os.environ['SCHEMA_VERSION']
host = os.environ.get('R2_PUBLIC_HOST', '')
s3 = boto3.client(
    's3',
    endpoint_url=os.environ['R2_ENDPOINT'],
    aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],
    aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],
    region_name='auto',
)

files = [
    ('dist/cradar-pack.json', f'cradar/pack/v{sv}/cradar-pack.json'),
    ('dist/cradar-tile-manifest.json', f'cradar/tiles/v{sv}/manifest.json'),
]
for local, key in files:
    if os.path.exists(local):
        s3.upload_file(local, bucket, key,
                       ExtraArgs={'Cache-Control': 'no-cache', 'ContentType': 'application/json'})
        print('uploaded', key)
    else:
        print('skip (missing)', local)

if host:
    s3.put_object(Bucket=bucket, Key='cradar/pack/latest.json',
                  Body=json.dumps({'schemaVersion': sv,
                                   'url': f'https://{host}/cradar/pack/v{sv}/cradar-pack.json'}),
                  ContentType='application/json', CacheControl='no-cache')
    print('uploaded cradar/pack/latest.json')
sys.exit(0)
