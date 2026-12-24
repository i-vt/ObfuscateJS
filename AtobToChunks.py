"""Stage 2: Base64-encode the input and split it into random chunks inside an IIFE."""
import argparse
import base64
import os
import random


def random_var(length=6, rng=None):
    rng = rng or random
    return ''.join(rng.choices('abcdefghijklmnopqrstuvwxyz', k=length))


def split_base64(s, min_chunk=3, max_chunk=10, rng=None):
    """Split a string into random chunks of [min_chunk, max_chunk] characters.

    Every chunk respects the bounds; the join of all chunks always equals `s`.
    """
    rng = rng or random
    chunks = []
    i = 0
    while i < len(s):
        remaining = len(s) - i
        if remaining <= max_chunk:
            chunks.append(s[i:])
            break
        else:
            max_valid_chunk = min(max_chunk, remaining - min_chunk)
            chunk_size = rng.randint(min_chunk, max_valid_chunk)
            chunks.append(s[i:i + chunk_size])
            i += chunk_size
    return chunks


def obfuscate_encoded_js(b64_string, rng=None):
    rng = rng or random
    chunks = split_base64(b64_string, rng=rng)
    # The four helper names must differ from each other: a collision such as
    # atob_var == joiner_var would overwrite the joined payload before use.
    used = set()

    def fresh_name():
        name = random_var(rng=rng)
        while name in used:
            name = random_var(rng=rng)
        used.add(name)
        return name

    arr_var = fresh_name()
    joiner_var = fresh_name()
    atob_var = fresh_name()
    unesc_var = fresh_name()
    esc_var = fresh_name()
    func_var = fresh_name()

    array_js = "[" + ','.join(f'"{chunk}"' for chunk in chunks) + "]"

    # escape() + decodeURIComponent() turn atob()'s Latin-1 byte string back
    # into proper UTF-8 text, so payloads with non-ASCII characters survive.
    return f"""(function() {{
    var {arr_var} = {array_js};
    var {joiner_var} = {arr_var}.join("");
    var {atob_var} = this["\\x61\\x74\\x6f\\x62"];
    var {unesc_var} = this["\\x64\\x65\\x63\\x6f\\x64\\x65\\x55\\x52\\x49\\x43\\x6f\\x6d\\x70\\x6f\\x6e\\x65\\x6e\\x74"];
    var {esc_var} = this["\\x65\\x73\\x63\\x61\\x70\\x65"];
    var {func_var} = Function;
    {func_var}({unesc_var}({esc_var}({atob_var}({joiner_var}))))();
}})();"""


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Base64-encode JavaScript and split it into obfuscated chunks."
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', '-f', type=str, help="Path to the JavaScript file to encode.")
    group.add_argument('--code', '-c', type=str, help="Raw JavaScript code to encode.")

    parser.add_argument('--output', '-o', type=str, help="Output file to write the result to (optional).")
    parser.add_argument('--seed', type=int, default=None, help="Random seed for reproducible output.")

    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    if args.file:
        if not os.path.exists(args.file):
            raise FileNotFoundError(f"File not found: {args.file}")
        with open(args.file, 'r', encoding='utf-8') as f:
            js_code = f.read()
    else:
        js_code = args.code

    b64_encoded = base64.b64encode(js_code.encode('utf-8')).decode('utf-8')
    obfuscated_js = obfuscate_encoded_js(b64_encoded, rng=rng)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(obfuscated_js)
        print(f"Obfuscated code written to {args.output}")
    else:
        print(obfuscated_js)


if __name__ == '__main__':
    main()
