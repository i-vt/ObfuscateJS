"""Stage (new): Obfuscate string literals with random hex/unicode escape sequences.

"hello world" becomes e.g. "\\x68\\u0065l\\x6c\\u006f ..." - identical at runtime,
but unreadable in source form. Only simple printable-ASCII strings without
existing escapes are touched, so the transformation is always semantics-preserving.
Escapes are never applied to non-ASCII characters: a \\x escape reads exactly two
hex digits in JavaScript, so anything above U+00FF would be corrupted.
"""
import argparse
import random
import re

# Quoted strings of printable ASCII (space..~, excluding quotes and backslash)
# with no existing escapes. The backreference makes the closing quote match.
STRING_RE = re.compile(
    r'''(?P<quote>["'])(?P<content>[\x20-\x21\x23-\x26\x28-\x5b\x5d-\x7e]{2,120})(?P=quote)'''
)


def escape_char(ch, rng):
    """Escape a single ASCII char as \\xHH or \\u00HH (randomly chosen)."""
    if rng.random() < 0.5:
        return f"\\x{ord(ch):02x}"
    return f"\\u{ord(ch):04x}"


def escape_string_content(content, rng=None, escape_ratio=0.85):
    """Escape most characters of a string's content; a few stay readable."""
    rng = rng or random
    escape_ratio = max(0.0, min(1.0, escape_ratio))
    return ''.join(
        escape_char(ch, rng) if rng.random() < escape_ratio else ch
        for ch in content
    )


def obfuscate_strings(js_code, ratio=0.8, rng=None):
    """Rewrite `ratio` of eligible string literals using escape sequences."""
    rng = rng or random
    ratio = max(0.0, min(1.0, ratio))

    def repl(match):
        if rng.random() < ratio:
            quote = match.group('quote')
            return quote + escape_string_content(match.group('content'), rng=rng) + quote
        return match.group(0)

    return STRING_RE.sub(repl, js_code)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Obfuscate string literals with random hex/unicode escapes."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', '-f', type=str, help="Path to the JavaScript file to process.")
    group.add_argument('--code', '-c', type=str, help="Raw JavaScript code to process.")
    parser.add_argument('--output', '-o', type=str, help="Output file to write the result to (optional).")
    parser.add_argument('--ratio', '-r', type=float, default=0.8,
                        help="Fraction of strings to obfuscate, 0.0-1.0 (default: 0.8).")
    parser.add_argument('--seed', type=int, default=None, help="Random seed for reproducible output.")

    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    if args.file:
        with open(args.file, 'r', encoding='utf-8') as f:
            js_code = f.read()
    else:
        js_code = args.code

    obfuscated = obfuscate_strings(js_code, ratio=args.ratio, rng=rng)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(obfuscated)
        print(f"Output written to {args.output}")
    else:
        print(obfuscated)


if __name__ == "__main__":
    main()
