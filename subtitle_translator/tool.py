"""Machine-readable, model-independent CLI: python -m subtitle_translator.tool."""

import argparse
import json
from pathlib import Path
import sys
import time

from .project.common import _request_id
from .project.errors import ProjectError
from .project.operations import NEW_OPERATIONS, READS, WRITES
from .project.recovery import backup_workspace, restore_workspace, remember, reconcile
from .project.service import API_VERSION, ProjectService


class ToolParser(argparse.ArgumentParser):
    def error(self, message):
        raise ProjectError("invalid_arguments", message)


def _common(parser, root=False):
    default = str(Path.cwd() / ".local" / "subtitle-assistant") if root else argparse.SUPPRESS
    parser.add_argument("--workspace", default=default, help="Workspace directory; default: .local/subtitle-assistant in current directory")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        default=False if root else argparse.SUPPRESS, help="One JSON result on stdout")


def build_parser():
    parser = ToolParser(description="Subtitle Assistant external-agent subtitle tool")
    _common(parser, root=True)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("capabilities", "doctor"):
        _common(commands.add_parser(name))
    project = commands.add_parser("project")
    actions = project.add_subparsers(dest="action", required=True)
    imp = actions.add_parser("import", help="Import a complete, valid SRT into a persistent project")
    imp.add_argument("--input", required=True)
    imp.add_argument("--source", default="en")
    imp.add_argument("--target", default="hu")
    imp.add_argument("--name")
    imp.add_argument("--encoding")
    imp.add_argument("--request-id")
    _common(imp)
    inspect = actions.add_parser("inspect", help="Inspect a source file or stored project")
    choice = inspect.add_mutually_exclusive_group(required=True)
    choice.add_argument("--input")
    choice.add_argument("--project")
    inspect.add_argument("--encoding")
    _common(inspect)
    for name in ("status", "validate"):
        leaf = actions.add_parser(name)
        leaf.add_argument("--project", required=True)
        _common(leaf)
    listing = actions.add_parser("list")
    listing.add_argument("--limit", type=int, default=50)
    listing.add_argument("--cursor")
    _common(listing)
    export = actions.add_parser("export")
    export.add_argument("--project", required=True)
    export.add_argument("--output", required=True)
    export.add_argument("--variant", choices=("source", "original", "target", "draft"), default="source")
    export.add_argument("--expected-revision", type=int)
    export.add_argument("--request-id")
    _common(export)
    entries = commands.add_parser("entry")
    entry_actions = entries.add_subparsers(dest="action", required=True)
    listing = entry_actions.add_parser("list")
    listing.add_argument("--project", required=True)
    listing.add_argument("--limit", type=int, default=50)
    listing.add_argument("--cursor")
    _common(listing)
    for name in ("edit", "restore"):
        leaf = entry_actions.add_parser(name)
        leaf.add_argument("--request", required=True, help="JSON request file, or - for stdin")
        _common(leaf)
    history = entry_actions.add_parser("history")
    history.add_argument("--project", required=True)
    history.add_argument("--entry", required=True)
    _common(history)
    batch = commands.add_parser("batch")
    batch_actions = batch.add_subparsers(dest="action", required=True)
    for name in ("prepare", "submit"):
        leaf = batch_actions.add_parser(name)
        leaf.add_argument("--request", required=True)
        _common(leaf)
    get = batch_actions.add_parser("get")
    get.add_argument("--batch", required=True)
    _common(get)
    job = commands.add_parser("job")
    job_actions = job.add_subparsers(dest="action", required=True)
    for name in ("activity", "control"):
        leaf = job_actions.add_parser(name)
        leaf.add_argument("--request", required=True)
        _common(leaf)
    status = job_actions.add_parser("status")
    status.add_argument("--project", required=True)
    _common(status)
    issues = commands.add_parser("issue").add_subparsers(dest="action", required=True)
    listing = issues.add_parser("list")
    listing.add_argument("--project", required=True)
    listing.add_argument("--limit", type=int, default=50)
    listing.add_argument("--cursor")
    _common(listing)
    context = commands.add_parser("context").add_subparsers(dest="action", required=True)
    for name in ("get", "analyze", "history"):
        leaf = context.add_parser(name)
        leaf.add_argument("--project", required=True)
        if name != "get":
            leaf.add_argument("--limit", type=int, default=50)
            leaf.add_argument("--cursor")
        _common(leaf)
    library = commands.add_parser("library").add_subparsers(dest="action", required=True)
    _common(library.add_parser("get"))
    proposal = commands.add_parser("proposal").add_subparsers(dest="action", required=True)
    for leaf in (context.add_parser("edit"), proposal.add_parser("decide"), library.add_parser("edit")):
        leaf.add_argument("--request", required=True)
        _common(leaf)
    workspace = commands.add_parser("workspace").add_subparsers(dest="action", required=True)
    migrate = workspace.add_parser("migrate")
    migrate.add_argument("--expected-version", type=int, default=1)
    _common(migrate)
    backup = workspace.add_parser("backup")
    backup.add_argument("--output", required=True)
    _common(backup)
    restore = workspace.add_parser("restore")
    restore.add_argument("--input", required=True)
    restore.add_argument("--sha256", required=True)
    _common(restore)
    vision = commands.add_parser("vision", help="Explicit local-only Ollama image tests").add_subparsers(
        dest="action", required=True)
    for action in ("probe", "ask"):
        command = vision.add_parser(action)
        _common(command)
        command.add_argument("--model", required=True)
        if action == "ask":
            command.add_argument("--project", required=True)
            command.add_argument("--frame-id", required=True)
            command.add_argument("--question", required=True)
    groups = {}
    for operation in NEW_OPERATIONS:
        name, action = operation.split(".")
        if name not in groups:
            groups[name] = commands.add_parser(name).add_subparsers(dest="action", required=True)
        leaf = groups[name].add_parser(action)
        _common(leaf)
        leaf.add_argument("--request", required=name not in ("workflow", "proofread"), help="JSON file or - for stdin")
        if name == "proofread":
            leaf.add_argument("--run-id")
            if operation in WRITES:
                leaf.add_argument("--request-id")
            if action == "start":
                leaf.add_argument("--parts", type=int)
            if action == "changes":
                leaf.add_argument("--project", dest="project_id")
                leaf.add_argument("--limit", type=int)
                leaf.add_argument("--cursor")
                leaf.add_argument("--reason")
            if action in ("packet", "check", "submit"):
                leaf.add_argument("--actor")
                leaf.add_argument("--index", type=int)
                leaf.add_argument("--part", type=int)
            if action == "packet":
                leaf.add_argument("--plain", action="store_true")
            if action in ("check", "submit"):
                leaf.add_argument("--ticket")
                leaf.add_argument("--answer", help="UTF-8 corrections file or - for standard input")
            if action == "submit":
                leaf.add_argument("--reviewed", action="store_true")
        if operation == "review.report":
            leaf.add_argument("--output", help="Export all matching timecoded findings to a new JSON file")
        if operation == "video.frame":
            leaf.add_argument("--output", help="Write one JPEG to a new local file instead of returning base64")
        if name != "workflow":
            continue
        if action != "start":
            leaf.add_argument("--run-id")
        if operation in WRITES:
            leaf.add_argument("--request-id")
            leaf.add_argument("--actor")
        if action in ("resume", "packet", "draft", "check"):
            leaf.add_argument("--batch-id")
            leaf.add_argument("--changed-only", action="store_true")
        if action in ("packet", "draft", "check", "analyze"):
            leaf.add_argument("--part", type=int)
        if action in ("resume", "packet", "analyze"):
            leaf.add_argument("--ticket")
        if action == "verify":
            leaf.add_argument("--folder", help="Compare the entire original folder by SHA-256")
        elif action == "packet":
            leaf.add_argument("--plain", action="store_true", help="Compact UTF-8 agent exchange")
            leaf.add_argument("--brief", action="store_true", help="Print context and ticket only")
        elif action == "status":
            leaf.add_argument("--history", action="store_true")
            leaf.add_argument("--brief", action="store_true", help="Omit the full selection and job details")
            leaf.add_argument("--wait-for", choices=("context", "analyzed", "translation", "drafted", "proofreading", "finished"))
            leaf.add_argument("--timeout", type=int, default=300, help="Local wait limit in seconds, up to 1800")
        elif action == "analyze":
            leaf.add_argument("--scenes", nargs="+")
        elif action == "resume":
            leaf.add_argument("--story")
            leaf.add_argument("--scenes", nargs="+", help="Files with one start ordinal and description per line")
            leaf.add_argument("--answers", nargs="+", help="One UTF-8 answer file per part, in order")
            leaf.add_argument("--reviewed", action="store_true", help="Confirm agent review of the entire batch")
        elif action in ("check", "draft"):
            if action == "draft":
                leaf.add_argument("--reviewed", action="store_true", help="Record a language check for this section")
            leaf.add_argument("--answer", help="One UTF-8 answer file")
    api = commands.add_parser("api").add_subparsers(dest="action", required=True)
    serve = api.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=0)
    serve.add_argument("--allowed-root")
    _common(serve)
    call = api.add_parser("call")
    call.add_argument("--request", required=True)
    _common(call)
    _common(api.add_parser("stop"))
    _common(api.add_parser("probe"))
    gui = commands.add_parser("gui", help="Launch the local supervised subtitle editor")
    gui.add_argument("--host", default="127.0.0.1")
    gui.add_argument("--port", type=int, default=0)
    gui.add_argument("--allowed-root", help="Root for local video links and API file access (default: current directory)")
    gui.add_argument("--no-browser", action="store_true")
    _common(gui)
    request = commands.add_parser("request")
    request_actions = request.add_subparsers(dest="action", required=True)
    receipt = request_actions.add_parser("receipt")
    receipt.add_argument("--request-id", required=True)
    _common(receipt)
    inspect_request = request_actions.add_parser("reconcile")
    inspect_request.add_argument("--request-id", required=True)
    _common(inspect_request)
    return parser


def _watch(service, args):
    if not 1 <= args.timeout <= 1800:
        raise ProjectError("invalid_arguments", "Choose a wait limit of 1 to 1800 seconds")
    deadline = time.monotonic() + args.timeout
    while True:
        state = service.workflow_status(args.request_data)
        phase, parts = state["phase"], state.get("parts")
        ready = {phase}
        if phase == "context" and len(state["analysis"]) == parts:
            ready.add("analyzed")
        if phase == "translation" and state.get("batch_id") and len(state["draft_parts"]) == parts:
            ready.add("drafted")
        if phase == "translation" and not state.get("batch_id"):
            ready.discard("translation")
        if not args.wait_for or args.wait_for in ready or state["state"] != "running":
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            state["wait_timed_out"] = True
            break
        time.sleep(min(2, remaining))
    if args.brief:
        for key in ("project_ids", "queue", "job"):
            state.pop(key, None)
    return state


def _run(args):
    service = ProjectService(args.workspace)
    operation = args.command + "." + getattr(args, "action", "")
    if operation == "workflow.status":
        return _watch(service, args)
    if operation == "review.report" and args.output:
        return service.export_review(args.request_data, args.output)
    if operation == "video.frame" and args.output:
        import base64
        from .project.common import _atomic_create
        output = Path(args.output).expanduser().resolve()
        if output.suffix.lower() not in (".jpg", ".jpeg"):
            raise ProjectError("invalid_path", "Choose a new .jpg or .jpeg file")
        result = service.video_frame(args.request_data)
        _atomic_create(output, base64.b64decode(result.pop("image_base64")))
        return dict(result, output=str(output))
    if args.command == "vision":
        from .project.vision import probe, ask
        if args.action == "probe":
            return probe(args.model)
        return ask(service, args.model, args.project, args.frame_id, args.question)
    if operation in NEW_OPERATIONS:
        return getattr(service, NEW_OPERATIONS[operation])(args.request_data)
    if args.command == "capabilities":
        return service.capabilities()
    if args.command == "doctor":
        return service.doctor()
    if args.command == "request":
        return reconcile(service, args.request_id) if args.action == "reconcile" else service.receipt(args.request_id)
    if args.command == "workspace":
        if args.action == "backup":
            return backup_workspace(args.workspace, args.output)
        if args.action == "restore":
            return restore_workspace(args.workspace, args.input, args.sha256)
        return service.migrate_workspace(args.expected_version)
    if args.command == "library":
        return service.get_library() if args.action == "get" else service.edit_library(args.request_data)
    if args.command == "context":
        if args.action == "get":
            return service.get_context(args.project)
        if args.action == "analyze":
            return service.analyze_context(args.project, args.limit, args.cursor)
        if args.action == "history":
            return service.context_history(args.project, args.limit, args.cursor)
        return service.edit_context(args.request_data)
    if args.command == "proposal":
        return service.decide_proposal(args.request_data)
    if args.command == "entry":
        if args.action == "edit":
            return service.edit_entry(args.request_data)
        if args.action == "restore":
            return service.restore_entry(args.request_data)
        if args.action == "history":
            return service.entry_history(args.project, args.entry)
        return service.list_entries(args.project, args.limit, args.cursor)
    if args.command == "batch":
        if args.action == "get":
            return service.get_batch(args.batch)
        return service.prepare_batch(args.request_data) if args.action == "prepare" else service.submit_batch(args.request_data)
    if args.command == "job":
        if args.action == "status":
            return service.job_status(args.project)
        return service.job_activity(args.request_data) if args.action == "activity" else service.control_job(args.request_data)
    if args.command == "issue":
        return service.translation_issues(args.project, args.limit, args.cursor)
    if args.action == "import":
        return service.import_project(args.input, args.source, args.target, args.name, args.encoding, args.request_id)
    if args.action == "inspect":
        return service.inspect_source(args.input, args.encoding) if args.input else service.status(args.project)
    if args.action == "status":
        return service.status(args.project)
    if args.action == "validate":
        return service.validate(args.project)
    if args.action == "list":
        return service.list_projects(args.limit, args.cursor)
    return service.export_project(args.project, args.output, args.variant, args.expected_revision, args.request_id)


def _read_request(path):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result
    try:
        if path != "-":
            text = Path(path).read_text(encoding="utf-8-sig")
        elif hasattr(sys.stdin, "buffer"):
            # PowerShell can prefix piped UTF-8 JSON with a byte order mark.
            text = sys.stdin.buffer.read().decode("utf-8-sig")
        else:
            text = sys.stdin.read().removeprefix("\ufeff")
        result = json.loads(text, object_pairs_hook=unique_pairs,
                            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (UnicodeError, ValueError) as exc:
        raise ProjectError("invalid_request", "Request must contain a valid JSON object") from exc
    if not isinstance(result, dict):
        raise ProjectError("invalid_request", "Request must contain a JSON object")
    return result


def _workflow_args(args):
    result = {}
    for name in ("request_id", "actor", "folder", "run_id", "batch_id", "part", "ticket", "story",
                 "history", "changed_only", "reviewed", "index", "parts", "project_id", "limit", "cursor", "reason"):
        value = getattr(args, name, None)
        if value is not None and value is not False:
            result[name] = value

    def read(path):
        try:
            if path == "-" and args.command == "proofread":
                return sys.stdin.buffer.read().decode("utf-8-sig")
            return Path(path).read_text(encoding="utf-8-sig")
        except UnicodeError as exc:
            raise ProjectError("invalid_request", "Expected UTF-8 text") from exc

    if getattr(args, "answer", None):
        result["answer"] = read(args.answer)
    if getattr(args, "answers", None):
        result["answers"] = [read(path) for path in args.answers]
    if getattr(args, "scenes", None):
        scenes = []
        for path in args.scenes:
            for line in read(path).splitlines():
                start, _, value = line.partition(" ")
                if not start.isdecimal() or len(start) > 9 or not value.strip():
                    raise ProjectError("invalid_context", "Expected a scene start ordinal and description")
                scenes.append({"start": int(start), "value": value})
        result["scenes"] = scenes
    if args.request and result:
        raise ProjectError("invalid_request", "Use a JSON request or individual flags")
    return result


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    json_output = "--json" in argv
    request_id = None
    try:
        args = build_parser().parse_args(argv)
        json_output = args.json_output
        if args.command == "gui":
            from .project.gui_host import launch_gui
            result = launch_gui(args.workspace, args.host, args.port, args.allowed_root, args.no_browser)
            response = {"ok": True, "api_version": API_VERSION, "request_id": None,
                        "data": result, "warnings": []}
            if json_output:
                print(json.dumps(response, ensure_ascii=True))
            else:
                print("Subtitle Assistant ready: " + result["ui_url"])
            return 0
        if args.command == "api":
            from .project.http_api import api_request, serve_api, stop_api, probe_api
            if args.action == "serve":
                return serve_api(args.workspace, args.host, args.port, args.allowed_root)
            if args.action == "probe":
                response = {"ok": True, "api_version": API_VERSION, "request_id": None,
                            "data": probe_api(args.workspace), "warnings": []}
            elif args.action == "stop":
                response = stop_api(args.workspace)
            else:
                payload = _read_request(args.request)
                if set(payload) != {"operation", "arguments"}:
                    raise ProjectError("invalid_request", "API call needs operation and arguments")
                response = api_request(args.workspace, payload["operation"], payload["arguments"],
                                       timeout=180 if str(payload["operation"]).startswith("video.") else 10)
            print(json.dumps(response, ensure_ascii=True))
            return 0 if response["ok"] else 1
        operation = args.command + "." + getattr(args, "action", "")
        if hasattr(args, "request"):
            flags = _workflow_args(args) if args.command in ("workflow", "proofread") else {}
            args.request_data = _read_request(args.request) if args.request else flags
            if operation not in READS:
                request_id = _request_id(args.request_data.get("request_id"))
                args.request_data["request_id"] = request_id
                remember(args.workspace, operation, args.request_data)
        if args.command == "project" and args.action in ("import", "export"):
            request_id = args.request_id = _request_id(args.request_id)
            payload = (dict(input_path=str(Path(args.input).resolve()), source_language=args.source,
                            target_language=args.target, name=args.name, encoding=args.encoding)
                       if args.action == "import" else
                       dict(project_id=args.project, output_path=str(Path(args.output).resolve()),
                            variant=args.variant, expected_revision=args.expected_revision))
            remember(args.workspace, operation, dict(payload, request_id=request_id))
        result = _run(args)
        if operation == "proofread.packet" and args.plain and not json_output:
            from .project.proofread import compact
            sys.stdout.buffer.write((compact(result) + "\n").encode())
            return 0
        if operation == "workflow.packet" and (args.plain or args.brief) and not json_output:
            from .project.packets import compact
            sys.stdout.buffer.write((compact(result, args.brief) + "\n").encode())
            return 0
        request_id = result.pop("request_id", None)
        warnings = result.pop("warnings", [])
        response = {"ok": True, "api_version": API_VERSION, "request_id": request_id,
                    "data": result, "warnings": warnings}
    except ProjectError as exc:
        response = {"ok": False, "api_version": API_VERSION, "request_id": request_id,
                    "error": exc.to_dict(), "warnings": []}
    except OSError:
        response = {"ok": False, "api_version": API_VERSION, "request_id": request_id,
                    "error": {"code": "io_error", "message": "Cannot access the requested local file", "details": {}},
                    "warnings": []}
    if json_output:
        # ASCII escapes keep machine JSON valid even on legacy Windows code pages.
        print(json.dumps(response, ensure_ascii=True))
    elif response["ok"]:
        print(json.dumps(response["data"], ensure_ascii=False, indent=2))
    else:
        print(f"{response['error']['code']}: {response['error']['message']}", file=sys.stderr)
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
