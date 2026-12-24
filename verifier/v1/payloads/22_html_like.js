var s = "a <!-- b --> c <script>alert(1)</script> </scr"+"ipt>";
console.log(s);
console.log("</script> in string is fine in JS");
var re = /<\/?[a-z]+>/;
console.log(re.test("<div>"), re.test("plain"));
