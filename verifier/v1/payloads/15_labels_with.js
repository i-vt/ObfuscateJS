outer: for (var i = 0; i < 3; i++) {
  inner: for (var j = 0; j < 3; j++) {
    if (j === 1) continue outer;
    if (i === 2) break outer;
    console.log("pair", i, j);
  }
}
var obj = { a: 1 };
with (obj) { console.log("with a =", a); }
done: { console.log("labeled block"); }
