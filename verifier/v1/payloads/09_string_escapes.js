var dq = "double \"quoted\" \\ backslash \n tab\t end";
var sq = 'single \'quoted\' \\ end';
console.log(dq);
console.log(sq);
console.log("null \x00 hex \x41 unicode \u0042");
console.log('it\'s "mixed" \'quotes\'');
console.log("\${not_tpl} ${'real'}");
