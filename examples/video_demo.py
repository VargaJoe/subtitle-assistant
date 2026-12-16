"""Build a synthetic, isolated caption project and launch the regular editor."""

from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from subtitle_translator.project import media
from subtitle_translator.project.errors import ProjectError
from subtitle_translator.project.gui_host import launch_gui
from subtitle_translator.project.service import ProjectService
from subtitle_translator.project.recovery import remember

SOURCE = """1
00:00:00,500 --> 00:00:02,500
It's a square.

2
00:00:03,000 --> 00:00:05,000
Who said that?

3
00:00:05,500 --> 00:00:07,500
Green.
"""


def create_demo(folder):
    if not media.installed():
        raise SystemExit("A videódemóhoz FFmpeg és FFprobe szükséges. A szerkesztő külön is indítható.")
    folder.mkdir(parents=True, exist_ok=False)
    movie = folder / "demo.mkv"
    source = folder / "demo.en.srt"
    source.write_text(SOURCE, encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                    "color=c=0x143053:s=640x360:r=25:d=9", "-vf",
                    "drawbox=x=240:y=100:w=160:h=160:color=gold:t=fill:enable='between(t,2,4)',"
                    "drawbox=x=0:y=0:w=640:h=360:color=green:t=fill:enable='gte(t,6)'",
                    "-c:v", "ffv1", str(movie)], timeout=30, check=True)
    workspace = folder / "workspace"
    service = ProjectService(workspace)
    service.doctor()
    request = dict(input_path=str(source), name="Négyzet · szintetikus videódemó", request_id=str(uuid.uuid4()))
    remember(workspace, "project.import", request)
    project = service.import_project(**request)["project"]
    link = dict(project_id=project["project_id"], expected_project_revision=project["revision"],
                path=str(movie), offset_ms=1000, request_id=str(uuid.uuid4()))
    remember(workspace, "video.link", link)
    service.video_link(link)
    return workspace


if __name__ == "__main__":
    try:
        folder = ROOT / ".local" / "video-demo" / uuid.uuid4().hex[:12]
        workspace = create_demo(folder)
        print(f"Szintetikus videódemó · {workspace}\nVálaszd az első sort, majd a Videó a sornál gombot.")
        launch_gui(workspace, allowed_root=folder)
    except ProjectError as error:
        raise SystemExit(f"{error.code} · {error}") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit("Nem sikerült elkészíteni a helyi videódemót. Ellenőrizd az FFmpeg telepítését.") from error
