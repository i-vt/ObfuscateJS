var o = {
  _v: 1,
  get v() { return this._v; },
  set v(nv) { this._v = nv * 2; }
};
o.v = 21;
console.log(o.v);
Object.defineProperty(o, "frozen", { value: 7, writable: false, configurable: false });
console.log(o.frozen);
var p = new Proxy({}, { get: function(t, k) { return "proxy:" + k; } });
console.log(p.anything);
