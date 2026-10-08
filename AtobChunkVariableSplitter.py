"""Stage 3: Split the chunk array produced by AtobToChunks into separate variables."""
import argparse
import ast
import random
import re
import string

# Matches the first  var name = ["chunk","chunk",...];  declaration.
ARRAY_DECL_RE = re.compile(r'var\s+([A-Za-z_$][\w$]*)\s*=\s*(\[(?:\s*"[^"\n]*"\s*,?)+\])\s*;')


def extract_array(js_code):
    """Find the first chunk-array declaration.

    Returns (var_name, items, (start, end)) where (start, end) is the span of the
    whole declaration in `js_code`. Raises ValueError if none is found.
    """
    match = ARRAY_DECL_RE.search(js_code)
    if not match:
        raise ValueError(
            "No chunk array declaration found - is this the output of AtobToChunks.py?"
        )
    var_name = match.group(1)
    items = list(ast.literal_eval(match.group(2)))
    return var_name, items, (match.start(), match.end())


def generate_random_dict(size, length=15, rng=None):
    """Generate `size` unique random variable names keyed by chunk index."""
    rng = rng or random
    names = set()
    while len(names) < size:
        names.add(''.join(rng.choices(string.ascii_lowercase, k=rng.randint(5, length))))
    return {i: name for i, name in enumerate(sorted(names))}


def process_js(js_code, rng=None):
    """Replace the chunk array with one variable per chunk, then reassemble it."""
    rng = rng or random
    var_name, array_items, (start, end) = extract_array(js_code)
    my_dict = generate_random_dict(len(array_items), rng=rng)

    lines = []
    for index, item in enumerate(array_items):
        lines.append(f"    var {my_dict[index]} = '{item}';")
    lines.append(
        f"    var {var_name} = ["
        + ", ".join(my_dict[index] for index in range(len(array_items)))
        + "];"
    )
    replacement = "\n" + "\n".join(lines) + "\n    "

    return js_code[:start] + replacement + js_code[end:]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Split the AtobToChunks chunk array into separate variables."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', '-f', type=str, help="Path to the JavaScript file to process.")
    group.add_argument('--code', '-c', type=str, help="Raw JavaScript code to process.")

    parser.add_argument('--output', '-o', type=str, help="Output file to write the result to (optional).")
    parser.add_argument('--seed', type=int, default=None, help="Random seed for reproducible output.")
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    if args.file:
        with open(args.file, 'r', encoding='utf-8') as file:
            js_code = file.read()
    else:
        js_code = args.code

    modified_js = process_js(js_code, rng=rng)

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as file:
            file.write(modified_js)
        print(f"Processed JavaScript has been saved to {args.output}")
    else:
        print(modified_js)


if __name__ == "__main__":
    main()
