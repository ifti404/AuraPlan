"""Create the portable distribution archive with stable relative paths."""
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

# The speech model and Qt's binaries are large and already dense: deflating
# them costs minutes of CPU for a few percent, so they are stored instead.
STORE_ABOVE = 8 * 1024 * 1024


def main() -> int:
    source = Path(sys.argv[1]).resolve()
    destination = Path(sys.argv[2]).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    stored = 0
    with ZipFile(destination, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for path in source.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(source)
            # Keep local tasks and profiles out of distributable builds.
            if relative.parts[0].casefold() == "data":
                continue
            big = path.stat().st_size >= STORE_ABOVE
            archive.write(path, relative.as_posix(),
                          compress_type=ZIP_STORED if big else ZIP_DEFLATED,
                          compresslevel=None if big else 6)
            count += 1
            stored += 1 if big else 0
    size = destination.stat().st_size / (1024 ** 3)
    print(f"Created portable archive: {destination}")
    print(f"  {count} files ({stored} stored uncompressed), {size:.2f} GiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
