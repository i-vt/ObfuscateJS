function render(items) {
  return `<ul>
${items.map(function(i) { return `  <li>${i}</li>`; }).join("\n")}
</ul>`;
}
console.log(render(["a", "b"]));
var x = 5;
console.log(`val=${x > 3 ? "big" : "small"}`);
