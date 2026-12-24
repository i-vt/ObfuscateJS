var name = "world";
var tpl = `hello ${name}
second line ${1 + 2}
third "quoted" line`;
console.log(tpl);
function tag(strings, ...vals) { return strings.raw[0] + "|" + vals.join(","); }
console.log(tag`raw \n ${42}`);
var nested = `outer ${`inner ${name}`} end`;
console.log(nested);
