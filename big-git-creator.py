#!/usr/bin/env python3
import argparse
import os
import sys
import hashlib
import zlib
from datetime import datetime

def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate a synthetic nested Git repository structure for testing."
    )
    parser.add_argument("--dir", type=str, required=True, help="Target directory")
    parser.add_argument("--megabytes", type=int, default=1, help="Size of base files in MB")
    parser.add_argument("--depth", type=int, required=True, help="Nesting depth")
    parser.add_argument("--width", type=int, required=True, help="Width of each directory level")
    parser.add_argument("--ignore-warning", action="store_true", help="Ignore 1GB safety limit check")
    parser.add_argument(
        "--pattern",
        type=str,
        choices=["zeros", "ones", "incremental"],
        required=True,
        help="Data pattern for the base files"
    )
    return parser.parse_args()

def generate_file_content(pattern, size_bytes):
    """Generates file content based on the requested pattern string."""
    if pattern == "zeros":
        return b'\x00' * size_bytes

    elif pattern == "ones":
        return b'\xff' * size_bytes

    elif pattern == "incremental":
        # Create a single 256-byte sequence from 0x00 to 0xFF
        block_256 = bytes(range(256))
        # Calculate how many full 256-byte blocks fit into the size
        full_blocks = size_bytes // 256
        remainder = size_bytes % 256

        # Build the content efficiently using multiplication
        return (block_256 * full_blocks) + block_256[:remainder]

    else:
        raise ValueError(f"Unknown pattern: {pattern}")

def write_git_object(git_dir, obj_type, content):
    """Writes a loose Git object to the .git/objects directory and returns its SHA-1 hash."""
    header = f"{obj_type} {len(content)}\x00".encode('utf-8')
    full_data = header + content
    sha1 = hashlib.sha1(full_data).hexdigest()

    obj_dir = os.path.join(git_dir, "objects", sha1[:2])
    obj_path = os.path.join(obj_dir, sha1[2:])

    os.makedirs(obj_dir, exist_ok=True)
    if not os.path.exists(obj_path):
        with open(obj_path, "wb") as f:
            f.write(zlib.compress(full_data))

    return sha1

def update_refs(git_dir, commit_sha):
    """Updates the master branch reference and ensures HEAD points to it."""
    refs_master_path = os.path.join(git_dir, "refs", "heads", "master")
    os.makedirs(os.path.dirname(refs_master_path), exist_ok=True)
    with open(refs_master_path, "w") as f:
        f.write(f"{commit_sha}\n")

    head_path = os.path.join(git_dir, "HEAD")
    with open(head_path, "w") as f:
        f.write("ref: refs/heads/master\n")

def create_commit_object(git_dir, tree_sha, parent_sha=None):
    """Creates a standard Git commit object."""
    commit_lines = [f"tree {tree_sha}"]
    if parent_sha:
        commit_lines.append(f"parent {parent_sha}")

    timestamp = int(datetime.now().timestamp())
    author_info = f"Generator <tool@synthetic.local> {timestamp} +0000"
    commit_lines.append(f"author {author_info}")
    commit_lines.append(f"committer {author_info}")
    commit_lines.append("")
    commit_lines.append("Synthetic structure generation step\n")

    content = "\n".join(commit_lines).encode('utf-8')
    return write_git_object(git_dir, "commit", content)

def create_basedir(git_dir, width, megabytes, pattern):
    """Step 0: Creates files using the selected pattern, binds them to a tree, and points master to the commit."""
    # 1. Generate the single blob matching the pattern size
    blob_size = megabytes * 1024 * 1024
    blob_content = generate_file_content(pattern, blob_size)
    blob_sha = write_git_object(git_dir, "blob", blob_content)

    # 2. Create tree containing 'width' files pointing to that same blob
    tree_content = bytearray()
    for i in range(width):
        filename = f"file-{i}.bin"
        entry_header = f"100644 {filename}\x00".encode('utf-8')
        entry_sha = bytes.fromhex(blob_sha)
        tree_content.extend(entry_header + entry_sha)

    tree_sha = write_git_object(git_dir, "tree", bytes(tree_content))

    # 3. Commit and update master
    commit_sha = create_commit_object(git_dir, tree_sha, parent_sha=None)
    update_refs(git_dir, commit_sha)
    return tree_sha, commit_sha

def create_outer(git_dir, width, current_tree_sha, parent_commit_sha):
    """Step >0: Restructures current tree as subdirectories inside a new tree."""
    tree_content = bytearray()
    for i in range(width):
        dirname = f"dir-{i}"
        entry_header = f"40000 {dirname}\x00".encode('utf-8')
        entry_sha = bytes.fromhex(current_tree_sha)
        tree_content.extend(entry_header + entry_sha)

    tree_sha = write_git_object(git_dir, "tree", bytes(tree_content))

    commit_sha = create_commit_object(git_dir, tree_sha, parent_sha=parent_commit_sha)
    update_refs(git_dir, commit_sha)
    return tree_sha, commit_sha

def main():
    args = parse_args()

    # Environment Pre-checks
    if not os.path.isdir(args.dir):
        print(f"Error: Target directory '{args.dir}' does not exist.", file=sys.stderr)
        sys.exit(1)

    git_dir = os.path.join(args.dir, ".git")
    if os.path.exists(git_dir):
        print(f"Error: Git repository already initialized at '{git_dir}'.", file=sys.stderr)
        sys.exit(1)

    # Safety Check: Checkout Size Calculation
    total_files = args.width ** (args.depth + 1)
    estimated_bytes = total_files * args.megabytes * 1024 * 1024
    limit_bytes = 1024 * 1024 * 1024 # 1 GB

    if estimated_bytes > limit_bytes and not args.ignore_warning:
        print(
            f"Error: Estimated git checkout size ({estimated_bytes / limit_bytes:.2f} GB) "
            f"exceeds the 1GB safety limit.\n"
            f"Use --ignore-warning to bypass this check.",
            file=sys.stderr
        )
        sys.exit(1)

    # Initialize barebones .git directory layout
    os.makedirs(os.path.join(git_dir, "objects"), exist_ok=True)
    os.makedirs(os.path.join(git_dir, "refs", "heads"), exist_ok=True)

    current_tree, current_commit = None, None

    # Iteratively build the tree depth
    for i in range(args.depth + 1):
        if i == 0:
            current_tree, current_commit = create_basedir(git_dir, args.width, args.megabytes, args.pattern)
        else:
            current_tree, current_commit = create_outer(git_dir, args.width, current_tree, current_commit)

    print(f"Successfully generated synthetic repository structure inside '{args.dir}'.")
    print(f"Pattern applied: {args.pattern}")
    print(f"Final Commit SHA: {current_commit}")

if __name__ == "__main__":
    main()
