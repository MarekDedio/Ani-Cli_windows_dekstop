from anistream_desktop.proxy import rewrite_playlist_urls


def test_rewrite_playlist_urls_updates_media_segments() -> None:
    playlist = "#EXTM3U\n#EXTINF:10,\nsegment-01.ts\n"
    base_url = "https://cdn.example.com/show/master.m3u8"

    rewritten = rewrite_playlist_urls(
        playlist,
        base_url,
        lambda target: f"http://127.0.0.1/proxy?url={target}",
    )

    assert "http://127.0.0.1/proxy?url=https://cdn.example.com/show/segment-01.ts" in rewritten


def test_rewrite_playlist_urls_updates_attribute_uris() -> None:
    playlist = '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="keys/key.bin"\n'
    base_url = "https://cdn.example.com/show/master.m3u8"

    rewritten = rewrite_playlist_urls(
        playlist,
        base_url,
        lambda target: f"http://127.0.0.1/proxy?url={target}",
    )

    assert 'URI="http://127.0.0.1/proxy?url=https://cdn.example.com/show/keys/key.bin"' in rewritten
