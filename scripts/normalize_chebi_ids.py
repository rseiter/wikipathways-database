"""
WikiPathways GPML ChEBI Identifier Normalizer
=============================================
This script scans WikiPathways GPML (XML) files to locate and fix broken or 
unprefixed ChEBI identifiers (e.g., '16761' -> 'CHEBI:16761'). 

It targets ONLY ChEBI database entries to avoid breaking gene/protein databases 
(like NCBI Gene/Entrez) which require naked numeric IDs.

Usage:
  1. Test mode (safely dry-runs or runs against a single pathway like WP4900):
     python scripts/normalize_chebi_ids.py --mode test --target WP4900

  2. Run against ALL pathways in the database repository:
     python scripts/normalize_chebi_ids.py --mode all

  3. Custom repository path if your relative layout differs:
     python scripts/normalize_chebi_ids.py --mode all --repo-path /path/to/wikipathways-database/pathways
"""

import argparse
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

# Default relative path to pathways directory from working directory or script directory
DEFAULT_REPO_PATH = "./pathways" if Path("./pathways").exists() else "../pathways"


def setup_arg_parser():
    """Defines command-line interface arguments."""
    parser = argparse.ArgumentParser(
        description="Fix naked ChEBI IDs in WikiPathways GPML files.",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        '-m', '--mode',
        choices=['test', 'all'],
        required=True,
        help="Execution mode. 'test' limits scope (defaults to WP4900), 'all' processes everything."
    )
    
    parser.add_argument(
        '-t', '--target',
        default='WP4900',
        help="The specific pathway ID to target when running in 'test' mode (default: WP4900)."
    )
    
    parser.add_argument(
        '-r', '--repo-path',
        default=DEFAULT_REPO_PATH,
        help=f"Path to the 'pathways' directory of your wikipathways-database fork (default: {DEFAULT_REPO_PATH})"
    )
    
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help="Scan files and display changes without writing modifications to disk."
    )
    
    return parser


def register_gpml_namespaces(file_path):
    """
    Parses XML namespaces from the source file and registers them globally.
    This prevents ElementTree from outputting ugly auto-generated prefixes 
    (like 'ns0:') when writing the corrected GPML file back to disk.
    """
    try:
        # Read the start of the file to extract the namespace map
        namespaces = dict([
            node for _, node in ET.iterparse(file_path, events=['start-ns'])
        ])
        for prefix, uri in namespaces.items():
            ET.register_namespace(prefix, uri)
        return True
    except Exception as e:
        print(f"    [!] Warning: Failed to pre-register namespaces for {file_path}: {e}")
        # Register standard GPML namespaces as fallbacks
        ET.register_namespace('', 'http://pathvisio.org/GPML/2013a')
        return False


def normalize_gpml_file(gpml_path, dry_run=False):
    """
    Parses a single GPML file, identifies naked/improper ChEBI IDs,
    normalizes them, and writes back the XML if changes were made.
    """
    gpml_p = Path(gpml_path)
    if not gpml_p.exists():
        print(f"[-] Error: GPML file not found: {gpml_p}")
        return False, 0
        
    # Ensure XML writer preserves namespace formats
    register_gpml_namespaces(gpml_p)
    
    try:
        tree = ET.parse(gpml_p)
        root = tree.getroot()
    except ET.ParseError as e:
        print(f"[-] XML Parse Error in file {gpml_p}: {e}")
        return False, 0

    # Auto-detect the namespace URI
    ns_prefix = ""
    if root.tag.startswith('{'):
        ns_prefix = root.tag.split('}')[0] + '}'
        
    file_modified = False
    nodes_fixed = 0
    
    # Locate all Xref elements in the GPML schema
    for xref in root.findall(f'.//{ns_prefix}Xref'):
        db = xref.get('Database')
        identifier = xref.get('ID')
        
        if db == 'ChEBI' and identifier:
            original_id = identifier.strip()
            corrected_id = None
            
            # Case 1: Raw numbers (naked IDs like "16761")
            if original_id.isdigit():
                corrected_id = f"CHEBI:{original_id}"
                
            # Case 2: Lowercase prefixes (like "chebi:16761")
            elif original_id.lower().startswith('chebi:'):
                prefix, num = original_id.split(':', 1)
                if prefix != 'CHEBI':
                    corrected_id = f"CHEBI:{num}"
                    
            # If a correction is staged, update the XML element
            if corrected_id and corrected_id != original_id:
                nodes_fixed += 1
                xref.set('ID', corrected_id)
                # Find matching node name label if available
                parent_datanode = root.find(f".//*[@{ns_prefix}Xref='{identifier}']")
                label = ""
                if parent_datanode is not None:
                    label = parent_datanode.get('TextLabel', '')
                
                label_str = f" ('{label}')" if label else ""
                print(f"    [+] Fix {db} ID: {original_id} -> {corrected_id}{label_str}")
                file_modified = True

    # If changes were made, serialize back to the original file
    if file_modified:
        if dry_run:
            print(f"    [Dry-Run] Would write changes to: {gpml_p.name}")
        else:
            try:
                # GPML standard requires UTF-8 declaration on output
                tree.write(gpml_p, encoding='utf-8', xml_declaration=True)
                print(f"    [!] Saved changes to: {gpml_p.name}")
            except Exception as e:
                print(f"    [-] Write Error saving {gpml_p}: {e}")
                return False, 0
                
    return file_modified, nodes_fixed


def run_normalization(repo_path, mode, target_id, dry_run):
    """
    Traverses directories, manages files in test or database wide mode,
    and reports clean summary analytics of completed transformations.
    """
    repo_p = Path(repo_path).resolve()
    print("=" * 65)
    print("        WikiPathways ChEBI GPML Identifier Normalizer        ")
    print("=" * 65)
    print(f"Target Path: {repo_p}")
    print(f"Run Mode:    {mode.upper()}")
    if dry_run:
        print("Dry Run:     ENABLED (No files will be modified)")
    print("-" * 65)
    
    if not repo_p.exists():
        print(f"[-] Error: Could not locate database directories at {repo_p}")
        print("    Please confirm your path is correct or override using --repo-path.")
        sys.exit(1)
        
    files_scanned = 0
    files_modified = 0
    total_nodes_fixed = 0
    
    if mode == 'test':
        # Limit processing scope strictly to the test target folder
        test_file = repo_p / target_id / f"{target_id}.gpml"
        
        print(f"[*] Scanning test target: {target_id}...")
        if test_file.exists():
            files_scanned += 1
            modified, fixed = normalize_gpml_file(test_file, dry_run)
            if modified:
                files_modified += 1
                total_nodes_fixed += fixed
        else:
            print(f"[-] Target file {test_file} not found. Testing lookup aborting.")
            
    elif mode == 'all':
        # Walk through all WP subdirectory folders under pathways
        print("[*] Crawling repository subdirectories...")
        for gpml_file in sorted(repo_p.glob("WP*/WP*.gpml")):
            files_scanned += 1
            pw_id = gpml_file.stem
            print(f"[*] Scanning {pw_id}...", end='\r')
            
            modified, fixed = normalize_gpml_file(gpml_file, dry_run)
            if modified:
                print(f"[*] Scanned {pw_id}: Updates applied!")
                files_modified += 1
                total_nodes_fixed += fixed
                        
        print("\n[*] Traversal finished!")
        
    print("-" * 65)
    print("SUMMARY RESULTS:")
    print("-" * 65)
    print(f"  - Total GPML files scanned:   {files_scanned}")
    print(f"  - Files containing fixes:     {files_modified}")
    print(f"  - Individual ID nodes fixed:  {total_nodes_fixed}")
    print("=" * 65)
    if files_modified > 0 and not dry_run:
        print("[!] Validation Check: Run a 'git diff' to review corrected strings.")
        print("[!] Ready for staging, testing, and submission to upstream remote!")
    else:
        print("[+] Everything is clean! No files were updated.")


if __name__ == "__main__":
    parser = setup_arg_parser()
    args = parser.parse_args()
    
    run_normalization(
        repo_path=args.repo_path,
        mode=args.mode,
        target_id=args.target,
        dry_run=args.dry_run
    )

