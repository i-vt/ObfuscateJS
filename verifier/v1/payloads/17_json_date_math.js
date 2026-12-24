var obj = { name: "test", items: [3, 1, 2], nested: { ok: true } };
console.log(JSON.stringify(obj));
console.log(JSON.stringify(obj, null, 2).split("\n").length);
console.log(JSON.parse('{"a":1}').a);
console.log(Math.max(1, 9, 4), Math.floor(3.7), (2 ** 10));
console.log("abc".padStart(6, "*"), "  trim  ".trim());
console.log([5,2,8].sort(function(a,b){return a-b;}).join("-"));
