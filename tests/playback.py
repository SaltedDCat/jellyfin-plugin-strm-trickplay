"""Exercise a fresh Jellyfin server, from repository installation to playback APIs."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "STRM Trickplay"


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def wait_for(check):
    for _ in range(120):
        try:
            result = check()
            if result:
                return result
        except (URLError, ConnectionError):
            pass
        time.sleep(1)
    raise RuntimeError(f"Timed out waiting for {check.__name__}")


def check_replacement(api, server, base_tile, expected_jpeg):
    def movies():
        items = json.loads(api("/Items?Recursive=true&IncludeItemTypes=Movie&Fields=Path,Trickplay"))["Items"]
        return {item["Path"]: item for item in items}

    names = ["Sidecar", "Internal", "Deleted"]
    for name in names:
        docker("exec", server, "cp", "/tmp/video.mp4", f"/media/{name}.mp4")
    api("/Library/Refresh", {})

    def originals_scanned():
        found = movies()
        return found if all(f"/media/{name}.mp4" in found for name in names) else None

    originals = wait_for(originals_scanned)
    internal_id = str(UUID(originals["/media/Internal.mp4"]["Id"]))
    roots = ["/media/Sidecar.trickplay", f"/config/data/trickplay/{internal_id[:2]}/{internal_id}",
             "/media/Deleted.trickplay"]
    for root in roots:
        layout = root + "/160 - 2x2"
        docker("exec", server, "mkdir", "-p", layout)
        docker("exec", server, "cp", base_tile, layout + "/0.jpg")

    replacements = ["/media/Sidecar.strm", "/media/Internal.STRM"]
    for replacement in replacements:
        docker("exec", server, "cp", "/media/Preview.strm", replacement)
    for name in names:
        docker("exec", server, "rm", f"/media/{name}.mp4")
    api("/Library/Refresh", {})

    def replacements_scanned():
        found = movies()
        if any(f"/media/{name}.mp4" in found for name in names):
            return None
        return found if all(found.get(path, {}).get("Trickplay") for path in replacements) else None

    found = wait_for(replacements_scanned)
    for path in replacements:
        item = found[path]
        item_id = UUID(item["Id"]).hex
        assert item_id != UUID(originals[path.rsplit(".", 1)[0] + ".mp4"]["Id"]).hex
        assert "160" in item["Trickplay"][item_id]
        url = f"/Videos/{item_id}/Trickplay/160/"
        playlist = api(url + "tiles.m3u8?MediaSourceId=" + item_id).decode()
        segment = next(line for line in playlist.splitlines() if line.startswith("0.jpg?"))
        assert api(url + segment) == expected_jpeg
    docker("exec", server, "test", "-f", roots[0] + "/160 - 2x2/0.jpg")
    docker("exec", server, "test", "!", "-d", roots[2])
    print("Verified same-name replacements for sidecar and internal storage, and ordinary deletion.")


def run(server, files, repository):
    def address():
        return "http://" + docker("port", server, "8096/tcp").splitlines()[0]

    base = address()
    auth = 'MediaBrowser Client="PluginTest", Device="CI", DeviceId="strm-test", Version="1"'

    def api(path, data=None):
        headers = {"Authorization": auth, "Content-Type": "application/json"}
        body = json.dumps(data).encode() if data is not None else None
        with urlopen(Request(base + path, data=body, headers=headers), timeout=30) as response:
            return response.read()

    def ready():
        return api("/health") == b"Healthy"

    wait_for(ready)
    password = secrets.token_urlsafe(24)
    api("/Startup/User")
    api("/Startup/User", {"Name": "tester", "Password": password})
    api("/Startup/Complete", {})
    user = json.loads(api("/Users/AuthenticateByName", {"Username": "tester", "Pw": password}))
    auth += ', Token="' + user["AccessToken"] + '"'
    print("Installing from plugin repository", flush=True)
    api("/Repositories", [{"Name": PLUGIN, "Url": repository, "Enabled": True}])
    catalog = json.loads(api("/Packages/" + quote(PLUGIN)))
    api("/Packages/Installed/" + quote(PLUGIN) + "?assemblyGuid=" + catalog["guid"], {})
    docker("restart", server)
    docker("restart", files)
    base = address()
    wait_for(ready)
    plugins = json.loads(api("/Plugins"))
    assert any(p["Name"] == PLUGIN and p["Status"] == "Active" for p in plugins), plugins

    print("Creating remote video, STRM and native Jellyfin tile sheets", flush=True)
    layout = "/media/Preview.trickplay/160 - 2x2"
    docker("exec", server, "mkdir", "-p", layout, "/media/Preview.trickplay/320 - 1x1")
    ffmpeg = ["exec", server, "/usr/lib/jellyfin-ffmpeg/ffmpeg", "-loglevel", "error",
              "-f", "lavfi", "-i"]
    docker(*ffmpeg, "color=blue:s=320x180", "-frames:v", "1", layout + "/0.jpg")
    docker(*ffmpeg, "color=red:s=320x180", "-frames:v", "1", layout + "/1.jpg")
    docker("exec", server, "cp", layout + "/0.jpg", "/media/Preview.trickplay/320 - 1x1/1.jpg")
    docker(*ffmpeg, "color=blue:s=160x90:r=1", "-t", "55", "-c:v", "libx264",
           "-movflags", "+faststart", "/tmp/video.mp4")
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        docker("cp", server + ":/tmp/video.mp4", temp)
        docker("cp", str(path / "video.mp4"), files + ":/srv/video.mp4")
        (path / "Preview.strm").write_text("http://127.0.0.1:9080/video.mp4\n")
        docker("cp", str(path / "Preview.strm"), server + ":/media/Preview.strm")
        (path / "Preview.nfo").write_text("<movie><title>Preview</title><runtime>1</runtime></movie>")
        docker("cp", str(path / "Preview.nfo"), server + ":/media/Preview.nfo")
        docker("exec", server, "cp", "/media/Preview.strm", "/media/NoPreviews.strm")
        api("/Library/VirtualFolders?name=Tests&paths=/media&collectionType=movies&refreshLibrary=true",
            {"LibraryOptions": {"EnableTrickplayImageExtraction": False, "SaveTrickplayWithMedia": False}})

        def scanned():
            items = json.loads(api("/Items?Recursive=true&IncludeItemTypes=Movie&Fields=Path,Trickplay"))["Items"]
            return {i["Path"]: i for i in items} if len(items) == 2 else None

        movies = wait_for(scanned)
        assert not movies["/media/NoPreviews.strm"].get("Trickplay")
        item = movies["/media/Preview.strm"]
        source_id = item["Id"].replace("-", "")
        widths = item["Trickplay"][source_id]
        assert set(widths) == {"160"}, widths
        info = widths["160"]
        assert (info["Width"], info["Height"], info["TileWidth"], info["TileHeight"]) == (160, 90, 2, 2)
        url = f"/Videos/{source_id}/Trickplay/160/"
        playlist = api(url + "tiles.m3u8?MediaSourceId=" + source_id).decode()
        assert "#EXT-X-TILES:RESOLUTION=160x90,LAYOUT=2x2" in playlist
        segments = [line for line in playlist.splitlines() if line and not line.startswith("#")]
        assert len(segments) == 2 and 4 < info["ThumbnailCount"] <= 8
        for index, segment in enumerate(segments):
            assert segment.startswith(f"{index}.jpg?MediaSourceId={source_id}")
            docker("cp", f"{server}:{layout}/{index}.jpg", temp)
            assert api(url + segment) == (path / f"{index}.jpg").read_bytes()
        try:
            api(url + "2.jpg")
        except HTTPError as error:
            assert error.code == 404
        else:
            raise AssertionError("Out-of-range sheet returned success")

        playback = json.loads(api(f"/Items/{source_id}/PlaybackInfo", {}))
        assert any(s["Path"] == "http://127.0.0.1:9080/video.mp4" for s in playback["MediaSources"])
        check_replacement(api, server, layout + "/0.jpg", (path / "0.jpg").read_bytes())
        print("Verified active plugin, remote playback source, manifest, HLS playlist and JPEG bytes.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", help="Install from a published manifest instead of the CI package")
    args = parser.parse_args()
    name = "strm-test-" + uuid4().hex[:10]
    files = name + "-files"
    server_image = "jellyfin/jellyfin:12.1"
    docker("run", "-d", "--name", name, "-p", "127.0.0.1::8096", server_image)
    try:
        docker("run", "-d", "--name", files, "--network", "container:" + name, "-w", "/srv",
               "python:3-alpine", "python", "-m", "http.server", "9080", "--bind", "127.0.0.1")
        try:
            repo = args.repository
            if repo is None:
                artifacts = ROOT / "artifacts"
                manifest = json.loads((artifacts / "manifest.json").read_text())
                version = manifest[0]["versions"][0]
                archive = Path(urlparse(version["sourceUrl"]).path).name
                docker("cp", str(artifacts / archive), files + ":/srv/" + archive)
                version["sourceUrl"] = "http://127.0.0.1:9080/" + archive
                with tempfile.TemporaryDirectory() as temp:
                    manifest_path = Path(temp) / "manifest.json"
                    manifest_path.write_text(json.dumps(manifest))
                    docker("cp", str(manifest_path), files + ":/srv/manifest.json")
                repo = "http://127.0.0.1:9080/manifest.json"
            run(name, files, repo)
        finally:
            docker("rm", "-fv", files)
    finally:
        docker("rm", "-fv", name)


if __name__ == "__main__":
    main()
