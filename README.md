# A Big Git

**120KB** git that consumes **32GB** of diskspace.

Demonstrating how git compression is very efficient for creating
  extremly small objects that unpacks to very large directories.

The libz compression makes simple files very small.

Tree objects enable trivial mass duplication of a file.

Tree objects enable trivial mass duplication of a directory.

Contents:

* [gigabytes](gigabytes)
  A lot of subdirs and files that are all the same.
* [big-git-creator.py](big-git-creator.py)
  A tool for creating a large git.
