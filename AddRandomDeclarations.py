"""Stage 5: Inject random unused variable declarations at random positions."""
import argparse
import random
import string
import sys

from jslineguard import safe_boundaries


def generate_random_name(length=None, rng=None, used=None):
    rng = rng or random
    length = length or rng.randint(6, 12)
    name = ''.join(rng.choices(string.ascii_lowercase, k=length))
    # Guarantee uniqueness so injected names never shadow or duplicate each other.
    while used is not None and name in used:
        name = ''.join(rng.choices(string.ascii_lowercase, k=length))
    if used is not None:
        used.add(name)
    return name


def generate_random_value(length=None, rng=None):
    rng = rng or random
    length = length or rng.randint(4, 10)
    return ''.join(rng.choices(string.ascii_letters, k=length))


def generate_random_var(rng=None, used=None):
    rng = rng or random
    name = generate_random_name(rng=rng, used=used)
    value = generate_random_value(rng=rng)
    return f"    var {name} = '{value}';"


def inject_random_vars(js_code, count=5, rng=None):
    rng = rng or random
    if count <= 0:
        return js_code
    lines = js_code.split("\n")
    # Only inject at boundaries where a new line cannot change the program:
    # never inside a template literal, string, or block comment.
    boundaries = safe_boundaries(js_code)
    if not boundaries:
        return js_code
    # choices() (not sample()) so `count` is honored exactly, even when it
    # exceeds the boundary count - several declarations may share a position.
    insert_positions = sorted(rng.choices(boundaries, k=max(0, count)))

    used_names = set()
    declarations = [generate_random_var(rng=rng, used=used_names) for _ in insert_positions]

    new_lines = []
    injection_idx = 0
    for i in range(len(lines) + 1):
        # while (not if): several declarations may share the same position
        while injection_idx < len(insert_positions) and i == insert_positions[injection_idx]:
            new_lines.append(declarations[injection_idx])
            injection_idx += 1
        if i < len(lines):
            new_lines.append(lines[i])

    return "\n".join(new_lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Inject random JS variable declarations into code at random positions."
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', '-f', type=str, help="Path to the JavaScript file to process.")
    group.add_argument('--code', '-c', type=str, help="Raw JavaScript code to process.")

    parser.add_argument('--output', '-o', type=str, help="Output file to write the result to (optional).")
    parser.add_argument('--count', '-n', type=int, default=5,
                        help="Number of random variables to inject (default: 5).")
    parser.add_argument('--seed', type=int, default=None, help="Random seed for reproducible output.")

    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    if args.file:
        try:
            with open(args.file, 'r', encoding='utf-8') as f:
                js_code = f.read()
        except Exception as e:
            print(f"Error reading file: {e}")
            sys.exit(1)
    else:
        js_code = args.code

    modified_js = inject_random_vars(js_code, count=args.count, rng=rng)

    if args.output:
        try:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(modified_js)
            print(f"Modified code written to {args.output}")
        except Exception as e:
            print(f"Error writing output: {e}")
            sys.exit(1)
    else:
        print(modified_js)


if __name__ == '__main__':
    main()
