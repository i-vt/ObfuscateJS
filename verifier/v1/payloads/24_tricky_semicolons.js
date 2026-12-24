function f() {
  return
  { a: 1 };
}
console.log(f());
var g = function() { return { a: 1 }; }
console.log(g().a);
var x = 1
, y = 2
console.log(x + y);
(function() { console.log("iife"); })();
[1, 2, 3].forEach(function(n) { console.log("n", n); });
