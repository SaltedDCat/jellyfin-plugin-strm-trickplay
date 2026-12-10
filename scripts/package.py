"""Build the archive and Jellyfin repository manifest from a Release build."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[1]
project = ET.parse(root / "src/StrmTrickplay.csproj")
version = project.findtext(".//Version")
assembly = project.findtext(".//AssemblyName") + ".dll"
abi = project.find(".//PackageReference[@Include='Jellyfin.Controller']").get("Version")
parser = argparse.ArgumentParser()
parser.add_argument("--repository", default="SaltedDCat/jellyfin-plugin-strm-trickplay")
parser.add_argument("--tag", default="v" + version)
args = parser.parse_args()
if args.tag != "v" + version:
    parser.error(f"expected tag v{version}")

out = root / "artifacts"
out.mkdir(exist_ok=True)
archive = out / f"strm-trickplay-{version}.zip"
with ZipFile(archive, "w", ZIP_DEFLATED) as package:
    package.write(root / "src/bin/Release/net10.0" / assembly, assembly)

manifest = [{
    "guid": "176b5893-e769-4c39-9654-e65ddae63c57",
    "name": "STRM Trickplay",
    "overview": "在 STRM 视频进度条上显示本地预览图。",
    "description": "读取 .strm 旁同名 .trickplay 目录中的 Jellyfin JPEG 拼图。",
    "owner": args.repository.split("/")[0],
    "category": "General",
    "versions": [{
        "version": version,
        "targetAbi": abi + ".0",
        "sourceUrl": f"https://github.com/{args.repository}/releases/download/{args.tag}/{archive.name}",
        "checksum": hashlib.md5(archive.read_bytes(), usedforsecurity=False).hexdigest(),
        "changelog": f"https://github.com/{args.repository}/releases/tag/{args.tag}",
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }],
}]
(out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
