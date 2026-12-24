// comment with 'quotes' and "quotes" and `backtick`
var re = /[`'"](\w+)[`'"]/;
function pick(s) {
  /* block
     with "quotes" */
  var m = re.exec(s);
  return m && m[1];
}
var t = `template ${pick("'hello'")} ${1 + 1}
second line ${`nested ${"deep"}`} "quoted"`;
var u = "unicode 中文 \u{1F600} é";
console.log(t);
console.log(u);
console.log(pick("\"world\""));
console.log(String.raw`raw\n${42}`);
var arr = [1, 2, 3].map(n => n * 2).filter(n => n > 2);
console.log(arr.join(","));
class P { constructor(v) { this.v = v; } get() { return this.v; } }
console.log(new P("cls").get());
try { null.x; } catch (e) { console.log("caught", e.name); }
console.log("end of kitchen sink");
