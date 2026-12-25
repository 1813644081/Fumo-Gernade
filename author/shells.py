import numpy as np


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1.0e-10)


def border(f):
    pairs = np.concatenate([f[:, [j, (j + 1) % 3]] for j in range(3)]).astype("i4")
    _, p, cnt = np.unique(np.sort(pairs, 1), axis=0, return_index=True, return_counts=True)
    assert cnt.max() <= 2
    B = pairs[p[cnt == 1]]
    assert len(B) == len(np.unique(B[:, 0])) == len(np.unique(B[:, 1]))
    return B


def shell(i, v, no, t, f, bevel):
    f = f.astype("i4")
    size = len(v)
    bdr = border(f)
    a, b = bdr.T
    out = np.zeros_like(no)
    d = unit(np.cross(v[b] - v[a], no[a] + no[b]))
    np.add.at(out, a, d)
    np.add.at(out, b, d)
    out = unit(out)
    thick = 0.102 if i == 4 else 0.115
    u = 0 if i == 4 else 0.225
    shift = 0.009 if bevel else 0.002
    v0 = v + (thick * u) * no - shift * out
    v1 = v - (thick * (1.0 - u)) * no - shift * out
    n0 = unit(no + (0.26 if bevel else 0.79) * out)
    n1 = unit(-no + (0.26 if bevel else 0.79) * out)
    V = [v0, v1]
    N = [n0, n1]
    T = [t, t]
    Z = [f, f[:, ::-1] + size]

    def quads(A, B, C, D):
        Z.append(np.stack([B, A, C], 1))
        Z.append(np.stack([B, C, D], 1))

    if bevel:
        r = np.full(size, -1, "i4")
        r[a] = np.arange(len(a)) + 2 * size
        V.append((v0[a] + v1[a]) * 0.5 + out[a] * 0.018)
        N.append(out[a])
        T.append(t[a])
        quads(a, b, r[a], r[b])
        quads(r[a], r[b], a + size, b + size)
    else:
        quads(a, b, a + size, b + size)
    V = np.concatenate(V)
    N = np.concatenate(N)
    T = np.concatenate(T)
    Z = np.concatenate(Z)
    # Relieve near-collinear notches formed by reducing the cloth pattern. Keep the shared rim closed.
    for _ in range(10):
        A, B, C = V[Z].transpose(1, 0, 2)
        p = np.einsum("ij,ij->i", np.cross(B - A, C - A), N[Z].mean(1))
        bad = np.flatnonzero(p <= 1e-7)
        if not len(bad):
            break
        for row in bad:
            ids = Z[row]
            ij = np.argmax(np.linalg.norm(V[ids] - V[np.roll(ids, -1)], axis=1))
            a, b, c = np.roll(ids, -ij)
            d = np.cross(N[ids].mean(0), V[b] - V[a])
            d /= max(1.0e-9, np.linalg.norm(d))
            r = max(0, 0.006 - np.dot(V[c] - V[a], d))
            V[c] += d * r
    return V, N, T, Z
