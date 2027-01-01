"""CLI для проверки закрепления образов; правила описаны в image_digests.py."""

import sys

from image_digests import main


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
