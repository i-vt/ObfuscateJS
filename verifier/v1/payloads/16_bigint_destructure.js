var big = 123456789012345678901234567890n;
console.log(big + 10n, typeof big);
var [x, , y, ...rest] = [1, 2, 3, 4, 5];
console.log(x, y, rest);
var { p, q: { r } = {} } = { p: "P", q: { r: "R" } };
console.log(p, r);
var maybe = null;
console.log(maybe?.deep?.value, maybe?.deep?.value ?? "default");
console.log(0 || "falsy", "" && "never", NaN ?? "nan-default");
