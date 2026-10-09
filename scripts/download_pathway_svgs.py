#!/usr/bin/env python3
import os
import re
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

# Determine repo root (parent of scripts/)
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent

USER_AGENT = "WikiPathways-Downloader/1.0 (bioinformatics-consulting)"

def get_svg_urls(wpid):
    return [
        f"https://wikipathways-data.wmcloud.org/current/svg/{wpid}.svg",
        f"https://www.wikipathways.org//wpi/wpi.php?action=downloadFile&type=svg&pwTitle=Pathway:{wpid}"
    ]

def fetch_svg(wpid, dest_path, overwrite=False):
    if dest_path.exists() and dest_path.stat().st_size > 500 and not overwrite:
        return (wpid, "SKIPPED", "Already exists")

    headers = {"User-Agent": USER_AGENT}
    for url in get_svg_urls(wpid):
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status == 200:
                    data = resp.read()
                    # Verify valid SVG XML header
                    header_snip = data[:300].decode("utf-8", errors="ignore").lower()
                    if "<svg" in header_snip or "<?xml" in header_snip:
                        tmp_path = dest_path.with_suffix(".svg.tmp")
                        with open(tmp_path, "wb") as f:
                            f.write(data)
                        tmp_path.replace(dest_path)
                        return (wpid, "SUCCESS", f"Downloaded from {url}")
        except Exception as e:
            continue

    return (wpid, "FAILED", "Could not fetch valid SVG from endpoints")

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Download WikiPathways native SVGs for local GPMLs.")
    parser.add_argument("--pathway", type=str, default=None, help="Target specific pathway ID (e.g., WP2525)")
    parser.add_argument("--workers", type=int, default=4, help="Parallel download threads (default: 4)")
    parser.add_argument("--overwrite", action="store_true", help="Force overwrite existing SVGs")
    args = parser.parse_args()

    print(f"Scanning for GPML files under: {REPO_ROOT}")
    gpml_files = list(REPO_ROOT.glob("**/*.gpml"))
    print(f"Found {len(gpml_files)} GPML pathway files.")

    tasks = []
    for gpml in gpml_files:
        match = re.search(r"(WP\d+)", gpml.name)
        if not match:
            continue
        wpid = match.group(1)
        if args.pathway and wpid != args.pathway:
            continue

        dest_svg = gpml.parent / f"{wpid}.svg"
        tasks.append((wpid, dest_svg))

    if not tasks:
        print("No matching pathways found.")
        return

    print(f"Processing {len(tasks)} pathways with {args.workers} workers...")
    success = 0
    skipped = 0
    failed = 0

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(fetch_svg, wpid, path, args.overwrite): wpid for wpid, path in tasks}
        for future in as_completed(futures):
            wpid, status, msg = future.result()
            if status == "SUCCESS":
                success += 1
                print(f"[OK] {wpid}: {msg}")
            elif status == "SKIPPED":
                skipped += 1
            else:
                failed += 1
                print(f"[FAIL] {wpid}: {msg}", file=sys.stderr)

    print("\nDownload Summary:")
    print(f"  Downloaded : {success}")
    print(f"  Skipped    : {skipped}")
    print(f"  Failed     : {failed}")
    print(f"  Total      : {len(tasks)}")

if __name__ == "__main__":
    main()
