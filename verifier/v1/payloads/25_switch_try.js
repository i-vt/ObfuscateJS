function classify(n) {
  switch (n) {
    case 0: return "zero";
    case 1:
    case 2: return "small";
    default: return "big";
  }
}
console.log(classify(0), classify(1), classify(2), classify(99));
try {
  throw new TypeError("custom");
} catch (e) {
  if (e instanceof TypeError) console.log("caught type:", e.message);
  else console.log("other");
} finally {
  console.log("finally");
}
try { JSON.parse("{bad"); } catch (e) { console.log("json err ok"); }
console.log("end");
