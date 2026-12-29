#!/usr/bin/env python3
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


def get_svg_urls(wpid):
  return [
      f"https://raw.githubusercontent.com/wikipathways/wikipathways-assets/main/pathways/{wpid}/{wpid}.svg",
      f"https://cdn.jsdelivr.net/gh/wikipathways/wikipathways-assets@main/pathways/{wpid}/{wpid}.svg",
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
          header_snip = (
              data[:300].decode("utf-8", errors="ignore").lower().strip()
          )
          if "<svg" in header_snip or "<?xml" in header_snip:
            tmp_path = dest_path.with_suffix(".svg.tmp")
            with open(tmp_path, "wb") as f:
              f.write(data)
            tmp_path.replace(dest_path)
            return (wpid, "SUCCESS", f"Downloaded from {url}")
    except Exception:
      continue

  return (wpid, "FAILED", f"Could not fetch valid SVG for {wpid}")


def main():
  import argparse

  parser = argparse.ArgumentParser(
      description="Download WikiPathways native SVGs for local GPMLs."
  )
  parser.add_argument(
      "--pathway",
      type=str,
      default=None,
      help="Target specific pathway ID (e.g., WP2525)",
  )
  parser.add_argument(
      "--workers",
      type=int,
      default=8,
      help="Parallel download threads (default: 8)",
  )
  parser.add_argument(
      "--overwrite", action="store_true", help="Force overwrite existing SVGs"
  )
  args = parser.parse_args()

  gpml_files = list(REPO_ROOT.glob("**/*.gpml"))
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
  success, skipped, failed = 0, 0, 0

  with ThreadPoolExecutor(max_workers=args.workers) as executor:
    futures = {
      executor.submit(fetch_svg, wpid, path, args.overwrite): wpid
      for wpid, path in tasks
    }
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

  print(
      f"\nDownload Summary: {success} downloaded, {skipped} skipped, {failed}"
      f" failed (Total: {len(tasks)})"
  )


if __name__ == "__main__":
  main()