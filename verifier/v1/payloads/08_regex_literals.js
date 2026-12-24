var re1 = /["']/;
var re2 = /[a-z]+\d{2,4}/g;
var re3 = /\/\//;
var s = 'say "hi" or \'bye\' 1234';
console.log(re1.test(s), s.match(re2));
console.log("path//x".replace(re3, "@@"));
var a = 10, b = 4;
console.log(a / b / 2, "division not regex");
console.log(/^\d+$/.test("12345"), /^\d+$/.test("12a"));
