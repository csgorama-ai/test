import json
import os
import re
import sys

LAUNCHERS_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(LAUNCHERS_DIR, "runners_config.json")


def load_config():
    if not os.path.exists(CONFIG_PATH):
        return {"next_number": 1, "runners": []}
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
    config.setdefault("next_number", 1)
    config.setdefault("runners", [])
    return config


def save_config(config):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
        f.write("\n")


def same_path(left, right):
    return os.path.normcase(os.path.abspath(left)) == os.path.normcase(os.path.abspath(right))


def issued_numbers(config):
    return {int(runner["number"]) for runner in config["runners"]}


def strip_issued_suffix(stem, issued):
    """Drop a trailing _N only when N is a number this registry already issued."""
    match = re.fullmatch(r"(.*)_(\d+)", stem)
    if match and int(match.group(2)) in issued:
        return match.group(1)
    return stem


def find_runner(config, path):
    for runner in config["runners"]:
        if same_path(runner["path"], path):
            return runner
    return None


def assign_number(config, path):
    """Keep the number when the full path is unchanged. A new path gets the next number."""
    existing = find_runner(config, path)
    if existing:
        return int(existing["number"]), os.path.abspath(path)

    number = int(config["next_number"])
    config["next_number"] = number + 1

    directory, filename = os.path.split(os.path.abspath(path))
    stem, ext = os.path.splitext(filename)
    base = strip_issued_suffix(stem, issued_numbers(config))
    new_path = os.path.join(directory, f"{base}_{number}{ext}")

    if not same_path(path, new_path):
        try:
            os.rename(path, new_path)
        except OSError as exc:
            # Common when the .bat is currently executing (WinError 32).
            # Keep the live path so the caller can continue.
            print(
                f"WARNING: could not rename to {new_path} ({exc}); keeping {path}",
                file=sys.stderr,
            )
            new_path = os.path.abspath(path)

    config["runners"].append({"number": number, "path": new_path})
    save_config(config)
    return number, new_path


def collect_batch_files():
    paths = []
    for dirpath, _, filenames in os.walk(LAUNCHERS_DIR):
        for name in filenames:
            if name.lower().endswith(".bat"):
                paths.append(os.path.join(dirpath, name))
    return sorted(paths, key=lambda item: item.lower())


def main():
    config = load_config()
    args = sys.argv[1:]
    path_only = False
    if args and args[0] == "--path-only":
        path_only = True
        args = args[1:]
    requested = os.path.abspath(args[0]) if args else None

    pending = []
    seen = set()
    # --path-only: only touch the requested file. Walking every launcher bat
    # can hit WinError 32 when another suite/bat is mid-run.
    if path_only and requested:
        seeds = [requested]
    else:
        seeds = [requested] if requested else []
        seeds = seeds + collect_batch_files()
    for path in seeds:
        if not path or not os.path.isfile(path):
            continue
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        pending.append(os.path.abspath(path))

    invoked_path = None
    for path in pending:
        number, new_path = assign_number(config, path)
        if not path_only:
            print(f"Runner {number}: {new_path}")
        if requested and same_path(path, requested):
            invoked_path = new_path

    if requested and invoked_path is None and os.path.isfile(requested):
        number, new_path = assign_number(config, requested)
        invoked_path = new_path
        if not path_only:
            print(f"Runner {number}: {new_path}")

    if path_only and invoked_path:
        print(invoked_path)


if __name__ == "__main__":
    main()
