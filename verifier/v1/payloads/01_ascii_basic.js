function fib(n) { return n <= 1 ? n : fib(n - 1) + fib(n - 2); }
var total = 0;
for (var i = 0; i < 10; i++) total += fib(i);
console.log("fib sum:", total);
console.log([1,2,3].map(function(x){ return x*x; }).join(","));
