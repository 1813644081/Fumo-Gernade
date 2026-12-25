// Orthographic inspection and hemisphere visibility for texture baking.
// All inputs are geometry retrieved from the supplied scene or the actual mod.
#include <algorithm>
#include <cmath>
#include <vector>
struct P {
  float x, y, z;
};
struct Frag {
  int i;
  float a, b;
};
static P mul(P a, float v) { return {a.x * v, a.y * v, a.z * v}; }
static P sub(P a, P b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
static P add(P a, P b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
static float dot(P a, P b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static P cross(P a, P b) {
  return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
static P unit(P a) {
  return mul(a, 1.f / std::sqrt(std::max(1e-20f, dot(a, a))));
}
static void draw(const P *v, int nf, const int *f, int w, int h, float *z,
                 Frag *o, bool cull = false) {
  std::fill(z, z + w * h, -1.e10f);
  if (o)
    std::fill(o, o + w * h, Frag{-1, 0, 0});
  for (int i = 0; i < nf; ++i) {
    P a = v[f[3 * i]], b = v[f[3 * i + 1]], c = v[f[3 * i + 2]];
    P u = sub(b, a), t = sub(c, a);
    float area = u.x * t.y - t.x * u.y;
    if ((cull && area >= 0) || std::abs(area) < 1e-10f)
      continue;
    int x0 = std::max(0, int(std::ceil(std::min({a.x, b.x, c.x})))),
        x1 = std::min(w - 1, int(std::floor(std::max({a.x, b.x, c.x}))));
    int y0 = std::max(0, int(std::ceil(std::min({a.y, b.y, c.y})))),
        y1 = std::min(h - 1, int(std::floor(std::max({a.y, b.y, c.y}))));
    if (x0 > x1 || y0 > y1)
      continue;
    float r = 1.f / area;
    for (int y = y0; y <= y1; ++y) {
      float y1a = (y - a.y) * t.x, y1b = (y - a.y) * u.x;
      for (int x = x0; x <= x1; ++x) {
        float l = ((x - a.x) * t.y - y1a) * r;
        if (l < -.000005f || l > 1.000005f)
          continue;
        float m = (y1b - (x - a.x) * u.y) * r;
        if (m < -.000005f || l + m > 1.000005f)
          continue;
        float d = a.z + u.z * l + t.z * m;
        int k = y * w + x;
        if (z[k] < d) {
          z[k] = d;
          if (o)
            o[k] = Frag{i, l, m};
        }
      }
    }
  }
}
extern "C" __declspec(dllexport) void eval_view(const P *v, int nf,
                                                const int *f, int w, int h,
                                                float *z, Frag *o, int cull) {
  draw(v, nf, f, w, h, z, o, cull != 0);
}
extern "C" __declspec(dllexport) void eval_ao(const P *v, const P *n, int nv,
                                              const int *f, int nf, int side,
                                              int samples, float *ao) {
  // Sample a low-discrepancy point set on the sphere. Weight every visible
  // direction by the cosine.
  std::vector<float> count(nv, .0001f), depth(side * side);
  std::vector<P> ps(nv);
  std::fill(ao, ao + nv, 0.f);
  P mn = v[0], mx = v[0];
  for (int j = 0; j < nv; j++) {
    mn = {std::min(mn.x, v[j].x), std::min(mn.y, v[j].y),
          std::min(mn.z, v[j].z)};
    mx = {std::max(mx.x, v[j].x), std::max(mx.y, v[j].y),
          std::max(mx.z, v[j].z)};
  }
  P center = mul(add(mn, mx), .5f);
  float extent = 0;
  for (int j = 0; j < nv; j++) {
    P q = sub(v[j], center);
    extent = std::max(extent, dot(q, q));
  }
  extent = std::sqrt(extent) * 2.04f;
  float scale = (side - 2) / extent;
  for (int i = 0; i < samples; i++) {
    float angle = i * 2.39996322973f;
    float k = 2 * (i + .5f) / samples - 1, rad = std::sqrt(1 - k * k);
    P w = {std::cos(angle) * rad, std::sin(angle) * rad, k};
    P u = unit(cross(P{0, 0, 1}, w)), t = cross(w, u);
    for (int j = 0; j < nv; j++) {
      P q = sub(v[j], center);
      ps[j] = {dot(q, u) * scale + side * .5f, dot(q, t) * scale + side * .5f,
               dot(q, w) * scale};
    }
    draw(ps.data(), nf, f, side, side, depth.data(), nullptr);
    for (int j = 0; j < nv; j++) {
      float inc = dot(w, n[j]);
      if (inc <= 0)
        continue;
      count[j] += inc;
      P q = ps[j];
      int x = int(q.x + .5f), y = int(q.y + .5f);
      float d = depth[y * side + x] - q.z;
      float bias = .85f / std::max(.20f, inc);
      if (d > bias)
        ao[j] += inc * std::min(1.f, d - bias);
    }
  }
  for (int j = 0; j < nv; j++)
    ao[j] = 1 - ao[j] / count[j];
}
