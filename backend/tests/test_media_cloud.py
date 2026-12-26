"""Uploads can live in an S3-compatible bucket (Cloudflare R2 / S3) - tested against a simulated S3."""
import pytest

moto = pytest.importorskip("moto")


@pytest.fixture()
def bucket(monkeypatch):
    import boto3
    from app import config
    from app.services import media_store
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with moto.mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="wander-media")
        for k, v in {"MEDIA_BACKEND": "s3", "S3_BUCKET": "wander-media", "S3_REGION": "us-east-1",
                     "MEDIA_PUBLIC_BASE_URL": "https://media.example.com/"}.items():
            monkeypatch.setattr(config, k, v)
        media_store.reset_store()
        yield boto3.client("s3", region_name="us-east-1")
        media_store.reset_store()


def test_files_go_to_the_bucket_with_long_caching(bucket, tmp_path):
    from app.services import media_store
    store = media_store.get_store()
    key = media_store.new_key("user1", "webp")
    store.put(key, b"img-bytes", "image/webp")
    obj = bucket.get_object(Bucket="wander-media", Key=key)
    assert obj["Body"].read() == b"img-bytes" and obj["ContentType"] == "image/webp" and "immutable" in obj["CacheControl"]
    assert media_store.url_for(key) == "https://media.example.com/" + key

    video = tmp_path / "v.mp4"
    video.write_bytes(b"video")
    vkey = media_store.new_key("user1", "mp4")
    store.put_file(vkey, str(video), "video/mp4")
    assert bucket.get_object(Bucket="wander-media", Key=vkey)["Body"].read() == b"video" and not video.exists()
    store.delete(key)
    assert bucket.list_objects_v2(Bucket="wander-media").get("KeyCount") == 1


def test_bad_keys_are_refused(bucket):
    from app.services import media_store
    with pytest.raises(ValueError):
        media_store.get_store().put("../other/x.webp", b"x", "image/webp")


def test_missing_settings_are_reported(monkeypatch):
    from app import config
    from app.services import media_store
    monkeypatch.setattr(config, "MEDIA_BACKEND", "s3")
    monkeypatch.setattr(config, "S3_BUCKET", None)
    media_store.reset_store()
    with pytest.raises(RuntimeError, match="S3_BUCKET"):
        media_store.get_store()
    media_store.reset_store()
