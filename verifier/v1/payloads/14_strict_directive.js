"use strict";
var x = 0o10 + 5;
try { undeclaredVar = 1; } catch (e) { console.log("strict:", e.name); }
function f(a, a2) { return a + a2; }
console.log(f(1, 2), x);
try { eval("010"); } catch (e) { console.log("eval octal err ok"); }
