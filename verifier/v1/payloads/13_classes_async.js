class Animal {
  constructor(name) { this.name = name; }
  speak() { return this.name + " speaks"; }
  static kind() { return "Animal"; }
}
class Dog extends Animal {
  speak() { return this.name + " barks"; }
}
console.log(new Dog("Rex").speak(), Animal.kind());
function* gen() { yield 1; yield 2; yield 3; }
console.log([...gen()].join(","));
async function main() {
  var v = await Promise.resolve(42);
  console.log("awaited", v);
}
main().then(function() { console.log("async done"); });
