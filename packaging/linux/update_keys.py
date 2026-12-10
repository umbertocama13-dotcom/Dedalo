"""Keys and signatures of the Dedalo updates (supplier's tool, never shipped).

From the repository root, with the backend environment:

    # ONCE: creates the key pair. The PRIVATE key stays on your computer, outside the repository.
    PYTHONPATH=backend backend/.venv/bin/python packaging/linux/update_keys.py keygen

    # For every update: signs the package, writes <package>.sig next to it.
    PYTHONPATH=backend backend/.venv/bin/python packaging/linux/update_keys.py sign packaging/linux/output/dedalo_2.2.0_amd64.deb

The public key is written to packaging/linux/update_public_key.txt: it is committed and
shipped with the program, which accepts only updates signed by the matching private key.
Lose the private key and no installed copy accepts your updates any more: back it up.
Whoever has it can send "updates" to your customers: keep it secret.
"""

import argparse
import os
import stat
import sys
from pathlib import Path

from desktop import updater

REPOSITORY = Path(__file__).resolve().parents[2]
DEFAULT_PRIVATE_KEY = Path.home() / ".config" / "dedalo-signing" / "update_private.key"
PUBLIC_KEY = Path(__file__).resolve().parent / "update_public_key.txt"


def keygen(private_path: Path) -> None:
    """Creates the key pair, refusing to overwrite or to write inside the repository."""
    if private_path.resolve().is_relative_to(REPOSITORY):
        raise SystemExit("The private key must not live inside the repository: choose another --private path.")
    if private_path.exists() or PUBLIC_KEY.exists():
        raise SystemExit(f"A key already exists ({private_path} or {PUBLIC_KEY}): not overwritten.")
    private, public = updater.generate_key_pair()
    private_path.parent.mkdir(parents=True, exist_ok=True)
    # Created readable by the owner only, never wider, even for an instant.
    descriptor = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(private)
    PUBLIC_KEY.write_text(public + "\n", encoding="utf-8")
    print(f"Private key: {private_path}  (back it up, keep it secret)")
    print(f"Public key:  {PUBLIC_KEY}  (commit it)")


def sign(package: Path, private_path: Path) -> None:
    """Writes <package>.sig."""
    signature = Path(f"{package}.sig")
    signature.write_text(updater.sign_package(package, private_path.read_text(encoding="utf-8").strip()), encoding="utf-8")
    # Checked at once with the public key that ships: a mismatch would reach the customer.
    updater.verify_signature(package, signature.read_text(encoding="utf-8"), PUBLIC_KEY.read_text(encoding="utf-8").strip())
    print(f"Signature written and verified: {signature}")


def main() -> None:
    """Parses the command line."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    keygen_parser = commands.add_parser("keygen", help="create the key pair (once)")
    keygen_parser.add_argument("--private", type=Path, default=DEFAULT_PRIVATE_KEY)
    sign_parser = commands.add_parser("sign", help="sign a package")
    sign_parser.add_argument("package", type=Path)
    sign_parser.add_argument("--private", type=Path, default=DEFAULT_PRIVATE_KEY)
    args = parser.parse_args()
    if args.command == "keygen":
        keygen(args.private)
    else:
        sign(args.package, args.private)


if __name__ == "__main__":
    sys.exit(main())
