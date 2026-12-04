// senda_tw_core.cpp: núcleo SENDA-TW para ruteo con ventanas de tiempo (VRPTW) de LATTIMEX.
// Licencia MIT (ver LICENSE). Explicación y resultados: paper/guia_senda_tw.pdf.
// Se usa con vecinos temporales (SENDA-TW2), H7 cada 3, sin eliminación ni patada.
#ifdef _WIN32
#define LTX_EXPORT __declspec(dllexport)
#else
#define LTX_EXPORT __attribute__((visibility("default")))
#endif
// Bucle: el de SENDA5 (cadenas vecinas + inserción voraz con parpadeo + recocido, solución en sitio) con
// capacidad y ventanas de tiempo duras. El vehículo puede llegar antes y esperar; debe iniciar el servicio
// dentro de la ventana y volver al depósito antes de su cierre.
//
// Revisión de ventana en tiempo constante por inserción: para cada cliente en ruta se guarda el inicio
// de servicio más temprano (est, hacia adelante) y el más tardío que mantiene factible el resto de la
// ruta (lst, hacia atrás). Insertar v entre a y b es factible si
//   inicio_v = max(e_v, fin_a + d(a,v)) <= l_v  y  inicio_v + s_v + d(v,b) <= lst_b.
// Tras cada cambio se recalculan est/lst de la ruta tocada (O(largo)).
//
// Vecinos temporales (stw_vecinos_temporales(1), la configuración SENDA-TW2 del motor): de los 15 vecinos
// de cada cliente, 10 son los más cercanos y 5 se eligen por compatibilidad de horario (llegar antes del
// cierre del siguiente cliente; orden por 5 × distancia + espera mínima inevitable).
//
// H7 (h7Every > 0): búsqueda local en sitio alrededor de lo reinsertado; sus movimientos se evalúan primero
// por distancia y sólo si mejoran se revisa el horario de las rutas.
//
// restore: al rechazar una iteración se limpian primero todas las rutas tocadas y después se restauran
// (restaurarlas una por una dejaba clientes sin ruta asignada). legacy = 1 reproduce el comportamiento
// anterior sólo para medir el efecto.
//
// Opcionales, apagados en el motor: eliminación de rutas (reOn, máquina de estados de SENDA5 con bolsa de
// pendientes) y patada contra el estancamiento (kickOn). stats: [8] patadas, [9] patadas fallidas,
// [10] delta 0, [11] iteraciones idénticas, [12] clientes sin ruta al final.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <random>
#include <vector>
#include <utility>
using std::vector;

namespace {

double now_s() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

struct Inst {
    int n, cap, fleet;
    const int* D;
    vector<int> dem, e, l, s;
    vector<vector<int>> nbr;
    int d(int a, int b) const { return D[(size_t)a * n + b]; }
};

const double CHAIN_MEAN = 10.0;
const int CHAIN_MAX = 10;
const double BLINK = 0.01;
const double T0 = 1.0, TEND = 0.01;
const int K_NBR = 15;
const double KICK_STALL = 0.05, KICK_FRAC = 0.20;

struct State {
    const Inst& I;
    vector<vector<int>> rt;
    vector<int> routeOf, posOf, load;
    vector<long long> est, lst;     // por cliente
    int nonEmpty = 0;
    explicit State(const Inst& in) : I(in), routeOf(in.n, -1), posOf(in.n, -1), est(in.n, 0), lst(in.n, 0) {}

    // Recalcula índices, carga y horarios; devuelve si la ruta es factible en horario.
    bool reindex(int ri) {
        const auto& r = rt[ri];
        int acc = 0;
        long long t = I.e[0];
        int prev = 0;
        bool ok = true;
        for (size_t p = 0; p < r.size(); ++p) {
            int v = r[p];
            routeOf[v] = ri; posOf[v] = (int)p; acc += I.dem[v];
            t = std::max<long long>(I.e[v], t + I.d(prev, v));
            est[v] = t;
            if (t > I.l[v]) ok = false;
            t += I.s[v]; prev = v;
        }
        if (!r.empty() && t + I.d(prev, 0) > I.l[0]) ok = false;
        long long z = I.l[0];
        int next = 0;
        for (int p = (int)r.size() - 1; p >= 0; --p) {
            int v = r[p];
            z = std::min<long long>(I.l[v], z - I.s[v] - I.d(v, next));
            lst[v] = z; next = v;
        }
        load[ri] = acc;
        return ok && acc <= I.cap;
    }
    // Fin de servicio en a (depósito: apertura) y último inicio admisible en b (depósito: cierre).
    long long endAt(int a) const { return a == 0 ? I.e[0] : est[a] + I.s[a]; }
    long long latest(int b) const { return b == 0 ? I.l[0] : lst[b]; }
    bool fits(int v, int a, int b) const {
        long long st = std::max<long long>(I.e[v], endAt(a) + I.d(a, v));
        if (st > I.l[v]) return false;
        return st + I.s[v] + I.d(v, b) <= latest(b);
    }
};

long long rdist(const Inst& I, const vector<int>& r) {
    if (r.empty()) return 0;
    long long t = I.d(0, r.front());
    for (size_t i = 0; i + 1 < r.size(); ++i) t += I.d(r[i], r[i + 1]);
    return t + I.d(r.back(), 0);
}

bool route_ok(const Inst& I, const vector<int>& r) {
    long long t = I.e[0]; int prev = 0, acc = 0;
    for (int v : r) {
        t = std::max<long long>(I.e[v], t + I.d(prev, v));
        if (t > I.l[v]) return false;
        t += I.s[v]; prev = v; acc += I.dem[v];
    }
    return acc <= I.cap && (r.empty() || t + I.d(prev, 0) <= I.l[0]);
}

}  // namespace

extern "C" {

// Activa o desactiva la selección de vecinos temporales (SENDA-TW2).
static bool vecinosTemporales = false;
LTX_EXPORT void stw_vecinos_temporales(int activar) {
    vecinosTemporales = activar != 0;
}


// routes_in: clientes por ruta separados por -1. cut_rel: instantes (s, relativos a la llamada) en que
// se guarda la mejor solución vigente; out: ncuts bloques de out_stride enteros, cada uno con rutas
// separadas por -1 y terminado en -2. stats: [iteraciones, aceptadas, mejoras, fallidas, h7 aplicados,
// eliminaciones intentadas, conservadas, revertidas].
LTX_EXPORT int stw_solve(int n, const int* dist, const int* dem, const int* early, const int* late,
                                    const int* service, int cap, int fleet, const int* routes_in, int len_in,
                                    double time_limit, unsigned long long seed, int h7Every, int reOn, int kickOn, int legacy,
                                    const double* cut_rel, int ncuts, int* out, int out_stride,
                                    long long* stats) {
    const double started = now_s();
    Inst I{n, cap, fleet, dist};
    I.dem.assign(dem, dem + n); I.e.assign(early, early + n); I.l.assign(late, late + n); I.s.assign(service, service + n);
    I.nbr.assign(n, {});
    for (int u = 1; u < n; ++u) {
        vector<int> o;
        for (int v = 1; v < n; ++v) if (v != u) o.push_back(v);
        std::sort(o.begin(), o.end(), [&](int a, int b) { int x = I.d(u, a), y = I.d(u, b); return x != y ? x < y : a < b; });
        if (vecinosTemporales && (int)o.size() > K_NBR) {
            // Se conservan los diez más próximos. Para los cinco restantes, preferir
            // un arco viable en algún sentido y penalizar la espera mínima inevitable.
            auto score = [&](int v) {
                const int d = I.d(u, v);
                auto directed = [&](int a, int b) {
                    const int first = I.e[a] + I.s[a] + d;
                    const int last = I.l[a] + I.s[a] + d;
                    return std::make_pair(first > I.l[b], 5 * d + std::max(0, I.e[b] - last));
                };
                return std::min(directed(u, v), directed(v, u));
            };
            // Evaluar una sola vez por vecino, fuera del comparador de ordenación.
            using Ranked = std::pair<std::pair<bool, int>, int>;
            vector<Ranked> extra;
            for (auto it = o.begin() + 10; it != o.end(); ++it)
                extra.emplace_back(score(*it), *it);
            std::partial_sort(extra.begin(), extra.begin()+5, extra.end());
            for (int j = 0; j < 5; ++j) o[10+j] = extra[j].second;
        }
        if ((int)o.size() > K_NBR) o.resize(K_NBR);
        I.nbr[u] = o;
    }
    State S(I);
    {
        vector<int> cur;
        for (int i = 0; i < len_in; ++i) {
            if (routes_in[i] < 0) { if (!cur.empty()) S.rt.push_back(cur); cur.clear(); }
            else cur.push_back(routes_in[i]);
        }
        if (!cur.empty()) S.rt.push_back(cur);
    }
    S.load.assign(S.rt.size(), 0);
    vector<int> custs;
    for (size_t ri = 0; ri < S.rt.size(); ++ri) {
        if (!S.reindex((int)ri)) return -1;
        for (int v : S.rt[ri]) custs.push_back(v);
    }
    S.nonEmpty = (int)S.rt.size();
    const int ncust = (int)custs.size();
    if (ncust == 0 || (int)S.rt.size() > fleet) return -1;
    vector<long long> stamp(S.rt.size(), 0);
    long long curDist = 0;
    for (auto& r : S.rt) curDist += rdist(I, r);
    long long bestDist = curDist;
    vector<vector<int>> best = S.rt;
    const double arc = (double)curDist / (double)(ncust + S.nonEmpty);
    const double t0 = T0 * arc, tEnd = TEND * arc;
    const double searchEnd = started + time_limit;
    std::mt19937_64 rng(seed);
    auto U = [&]() { return (double)(rng() >> 11) * (1.0 / 9007199254740992.0); };
    struct Saved { int ri; vector<int> r; };
    vector<Saved> saved; vector<int> removed;
    long long iters = 0, iterStamp = 0, accepted = 0, improved = 0, fails = 0, h7Applied = 0;
    double T = t0;
    int routeCap = fleet;
    // --- eliminación de rutas: bolsa de pendientes ---
    vector<int> pool, oldPool;
    long long P = 1;
    for (int v = 1; v < n; ++v) P = std::max<long long>(P, 2LL * ((long long)I.d(0, v) + I.d(v, 0)) + 1);
    long long demTot = 0; for (int v : custs) demTot += I.dem[v];
    const int kMin = (int)((demTot + cap - 1) / std::max(1, cap));
    const double reFirst = 0.15, reLast = 0.70, reRepair = 0.04, reProb = 0.06, reGap = 0.06;
    const int reMaxFail = 2;
    int reState = 0, reFails = 0, reTried = 0, reKept = 0, snapCap = 0;
    double reNext = reFirst, reT0 = 0;
    long long snapDist = 0, reMinCur = 0, reBest0 = 0;
    vector<vector<int>> snapRt;
    auto rebuild = [&]() {
        S.load.assign(S.rt.size(), 0); stamp.assign(S.rt.size(), 0);
        std::fill(S.routeOf.begin(), S.routeOf.end(), -1);
        S.nonEmpty = 0;
        for (size_t ri = 0; ri < S.rt.size(); ++ri) { S.reindex((int)ri); if (!S.rt[ri].empty()) ++S.nonEmpty; }
    };
    auto reRevert = [&](double p) {
        S.rt = snapRt; rebuild(); curDist = snapDist; pool.clear(); routeCap = snapCap;
        reState = 0; ++reFails; reNext = p + reGap;
    };
    auto reStep = [&](double p) {
        if (reState == 0) {
            if (p < reNext || p > reLast || S.nonEmpty <= kMin || S.nonEmpty < 2 || reFails >= reMaxFail) return;
            int vic = -1;
            for (int ri = 0; ri < (int)S.rt.size(); ++ri) {
                if (S.rt[ri].empty()) continue;
                if (vic < 0 || S.rt[ri].size() < S.rt[vic].size() || (S.rt[ri].size() == S.rt[vic].size() && S.load[ri] < S.load[vic])) vic = ri;
            }
            snapRt = S.rt; snapDist = curDist; snapCap = routeCap; reBest0 = bestDist;
            curDist -= rdist(I, S.rt[vic]);
            for (int v : S.rt[vic]) { S.routeOf[v] = -1; pool.push_back(v); }
            S.rt[vic].clear(); S.reindex(vic); --S.nonEmpty;
            routeCap = S.nonEmpty; ++reTried; reT0 = p; reState = 1;
        } else if (reState == 1) {
            if (pool.empty()) { reState = 2; reT0 = p; reMinCur = curDist; }
            else if (p - reT0 > reRepair) reRevert(p);
        } else if (p - reT0 > reProb) {
            if (reMinCur < snapDist || bestDist < reBest0) { reState = 0; ++reKept; reNext = p + reGap; }
            else reRevert(p);
        }
    };
    long long kicks = 0, kickFails = 0, zeroDelta = 0, identical = 0;
    double lastImpT = started, lastKickT = started;
    bool kickPending = false;
    vector<int> oldPrev(n, 0), oldNext(n, 0);
    const int kickSize = std::max(1, (int)std::lround(KICK_FRAC * ncust));
    vector<vector<vector<int>>> snaps(ncuts);
    int nextCut = 0;
    auto snapshotUpTo = [&](double t) {
        while (nextCut < ncuts && t > started + cut_rel[nextCut]) snaps[nextCut++] = best;
    };
    auto touch = [&](int ri) {
        if (stamp[ri] != iterStamp) { stamp[ri] = iterStamp; saved.push_back({ri, S.rt[ri]}); }
    };
    auto restore = [&]() {
        if (!legacy) for (auto& sv : saved) for (int v : S.rt[sv.ri]) S.routeOf[v] = -1;
        for (auto& sv : saved) {
            bool emptyNow = S.rt[sv.ri].empty();
            if (legacy) for (int v : S.rt[sv.ri]) S.routeOf[v] = -1;
            S.rt[sv.ri].swap(sv.r);
            S.reindex(sv.ri);
            bool emptyThen = S.rt[sv.ri].empty();
            if (emptyNow && !emptyThen) ++S.nonEmpty; else if (!emptyNow && emptyThen) --S.nonEmpty;
        }
    };
    vector<int> lsq; vector<uint8_t> inq(n, 0);

    while (true) {
        if ((iters & 127) == 0) {
            double now = now_s();
            if (now >= searchEnd) break;
            double prog = (now - started) / std::max(1e-9, searchEnd - started);
            T = t0 * std::pow(tEnd / t0, prog);
            if (reOn) reStep(prog);
            if (kickOn && !kickPending && reState == 0 && pool.empty() &&
                now - lastImpT > KICK_STALL * time_limit && now - lastKickT > KICK_STALL * time_limit)
                kickPending = true;
        }
        ++iters; ++iterStamp; saved.clear(); removed.clear();
        oldPool = pool;

        // --- destruir: cadenas en las rutas de los vecinos de un cliente semilla ---
        double lsmax = std::min((double)CHAIN_MAX, (double)ncust / (double)std::max(1, S.nonEmpty));
        double ksmax = std::max(1.0, 4.0 * CHAIN_MEAN / (1.0 + lsmax) - 1.0);
        int ks = (int)(U() * ksmax) + 1, ruined = 0;
        int seedC = custs[rng() % custs.size()];
        if (!pool.empty() && (rng() & 1)) seedC = pool[rng() % pool.size()];
        bool broken = false;
        auto ruinAt = [&](int v) {
            int ri = S.routeOf[v];
            if (ri < 0 || stamp[ri] == iterStamp) return;
            auto& r = S.rt[ri];
            int len = (int)r.size(), lt = std::max(1, std::min(len, (int)lsmax));
            int L = (int)(U() * lt) + 1, p = S.posOf[v];
            int lo = std::max(0, p - L + 1), hi = std::min(p, len - L);
            int st = lo + (int)(rng() % (uint64_t)(hi - lo + 1));
            touch(ri);
            for (int i = st; i < st + L; ++i) {
                oldPrev[r[i]] = i ? r[i - 1] : 0; oldNext[r[i]] = i + 1 < len ? r[i + 1] : 0;
                removed.push_back(r[i]); S.routeOf[r[i]] = -1;
            }
            r.erase(r.begin() + st, r.begin() + st + L);
            if (!S.reindex(ri)) broken = true;   // distancias truncadas: quitar puede atrasar
            if (r.empty()) --S.nonEmpty;
            ++ruined;
        };
        const bool kickIt = kickPending;
        if (kickIt) {
            for (int tries = 0; tries < 200 && (int)removed.size() < kickSize; ++tries) {
                int sc = custs[rng() % custs.size()];
                ruinAt(sc);
                for (int v : I.nbr[sc]) { if ((int)removed.size() >= kickSize) break; ruinAt(v); }
            }
        } else {
            ruinAt(seedC);
            for (int v : I.nbr[seedC]) { if (ruined >= ks) break; ruinAt(v); }
        }
        if (broken) { ++fails; if (kickIt) ++kickFails; restore(); continue; }
        for (int v : pool) removed.push_back(v);
        pool.clear();

        // --- reconstruir ---
        double m = U();
        if (m < 4.0 / 11.0) std::shuffle(removed.begin(), removed.end(), rng);
        else if (m < 8.0 / 11.0) std::sort(removed.begin(), removed.end(), [&](int a, int b) {
            return I.dem[a] != I.dem[b] ? I.dem[a] > I.dem[b] : a < b; });
        else if (m < 10.0 / 11.0) std::sort(removed.begin(), removed.end(), [&](int a, int b) {
            int da = I.d(0, a), db = I.d(0, b); return da != db ? da > db : a < b; });
        else std::sort(removed.begin(), removed.end(), [&](int a, int b) {
            int da = I.d(0, a), db = I.d(0, b); return da != db ? da < db : a < b; });
        bool ok = true;
        for (int v : removed) {
            const int dm = I.dem[v];
            long long bestD = (long long)4e18; int bRi = -1, bPos = 0;
            auto tryPos = [&](int ri, int pos) {
                const auto& r = S.rt[ri];
                int a = pos ? r[pos - 1] : 0, b = pos < (int)r.size() ? r[pos] : 0;
                if (kickIt && ((a != 0 && a == oldPrev[v]) || (b != 0 && b == oldNext[v]))) return;
                long long dd = (long long)I.d(a, v) + I.d(v, b) - I.d(a, b);
                if (dd < bestD && S.fits(v, a, b) && !(BLINK > 0.0 && U() < BLINK)) { bestD = dd; bRi = ri; bPos = pos; }
            };
            for (int w : I.nbr[v]) {
                int ri = S.routeOf[w];
                if (ri < 0 || S.load[ri] + dm > I.cap) continue;
                tryPos(ri, S.posOf[w]); tryPos(ri, S.posOf[w] + 1);
            }
            if (bRi < 0)
                for (int ri = 0; ri < (int)S.rt.size(); ++ri) {
                    if (S.rt[ri].empty() || S.load[ri] + dm > I.cap) continue;
                    for (int pos = 0; pos <= (int)S.rt[ri].size(); ++pos) tryPos(ri, pos);
                }
            bool canOpen = S.nonEmpty < routeCap && dm <= I.cap && S.fits(v, 0, 0);
            long long dNew = (long long)I.d(0, v) + I.d(v, 0);
            if (canOpen && (bRi < 0 || dNew < bestD)) {
                int slot = -1;
                for (int ri = 0; ri < (int)S.rt.size(); ++ri) if (S.rt[ri].empty()) { slot = ri; break; }
                if (slot < 0) { S.rt.emplace_back(); S.load.push_back(0); stamp.push_back(0); slot = (int)S.rt.size() - 1; }
                bRi = slot; bPos = 0;
            } else if (bRi < 0) {
                if (reState == 1) { pool.push_back(v); continue; }
                ok = false; break;
            }
            touch(bRi);
            if (S.rt[bRi].empty()) ++S.nonEmpty;
            S.rt[bRi].insert(S.rt[bRi].begin() + bPos, v);
            S.reindex(bRi);
        }
        if (!ok) { ++fails; if (kickIt) ++kickFails; restore(); pool = oldPool; continue; }

        // --- H7 con ventanas: búsqueda local en sitio sobre lo reinsertado ---
        if (h7Every > 0 && (iters % h7Every) == 0) {
            lsq.clear();
            auto push = [&](int v) { if (v != 0 && !inq[v]) { inq[v] = 1; lsq.push_back(v); } };
            for (int v : removed) push(v);
            size_t qh = 0; int applied = 0;
            vector<int> na, nb;
            while (qh < lsq.size()) {
                const int u = lsq[qh++]; inq[u] = 0;
                if (applied >= 50) continue;
                const int ru = S.routeOf[u]; if (ru < 0) continue;
                for (int v : I.nbr[u]) {
                    const int rv = S.routeOf[v]; if (rv < 0) continue;
                    const int iu = S.posOf[u], iv = S.posOf[v];
                    const auto& A = S.rt[ru]; const auto& B = S.rt[rv];
                    const int szA = (int)A.size(), szB = (int)B.size();
                    const int pu = iu ? A[iu - 1] : 0, nu = iu + 1 < szA ? A[iu + 1] : 0;
                    const int pv = iv ? B[iv - 1] : 0, nv = iv + 1 < szB ? B[iv + 1] : 0;
                    bool done = false;
                    auto commit2 = [&](vector<int>& x, vector<int>& y) {
                        if (!route_ok(I, x) || !route_ok(I, y)) return false;
                        touch(ru); touch(rv); S.rt[ru].swap(x); S.rt[rv].swap(y); return true;
                    };
                    if (ru != rv) {
                        const long long rem = (long long)I.d(pu, u) + I.d(u, nu) - I.d(pu, nu);
                        if (S.load[rv] + I.dem[u] <= I.cap) {                         // mover u junto a v
                            long long a = (long long)I.d(v, u) + I.d(u, nv) - I.d(v, nv) - rem;
                            long long b = (long long)I.d(pv, u) + I.d(u, v) - I.d(pv, v) - rem;
                            for (int k = 0; k < 2 && !done; ++k) {
                                long long dl = k == 0 ? std::min(a, b) : std::max(a, b);
                                if (dl >= 0) break;
                                bool after = (k == 0) == (a <= b);
                                na = A; na.erase(na.begin() + iu);
                                nb = B; nb.insert(nb.begin() + (after ? iv + 1 : iv), u);
                                done = commit2(na, nb);
                            }
                        }
                        if (!done && S.load[ru] - I.dem[u] + I.dem[v] <= I.cap && S.load[rv] - I.dem[v] + I.dem[u] <= I.cap) {
                            long long dl = (long long)I.d(pu, v) + I.d(v, nu) - I.d(pu, u) - I.d(u, nu)
                                         + I.d(pv, u) + I.d(u, nv) - I.d(pv, v) - I.d(v, nv);
                            if (dl < 0) { na = A; nb = B; na[iu] = v; nb[iv] = u; done = commit2(na, nb); }
                        }
                        if (!done) {                                                     // 2-opt*: cruzar colas
                            long long dl = (long long)I.d(u, nv) + I.d(v, nu) - I.d(u, nu) - I.d(v, nv);
                            if (dl < 0) {
                                na.assign(A.begin(), A.begin() + iu + 1); na.insert(na.end(), B.begin() + iv + 1, B.end());
                                nb.assign(B.begin(), B.begin() + iv + 1); nb.insert(nb.end(), A.begin() + iu + 1, A.end());
                                done = commit2(na, nb);
                            }
                        }
                        if (!done && nu != 0 && S.load[rv] + I.dem[u] + I.dem[nu] <= I.cap) {   // mover el par (u, nu)
                            const int nnu = iu + 2 < szA ? A[iu + 2] : 0;
                            const long long rem2 = (long long)I.d(pu, u) + I.d(nu, nnu) - I.d(pu, nnu);
                            long long dl = (long long)I.d(v, u) + I.d(nu, nv) - I.d(v, nv) - rem2;
                            if (dl < 0) {
                                na = A; na.erase(na.begin() + iu, na.begin() + iu + 2);
                                nb = B; nb.insert(nb.begin() + iv + 1, nu); nb.insert(nb.begin() + iv + 1, u);
                                done = commit2(na, nb);
                            }
                        }
                    } else if (v != pu && v != nu) {                                     // mover u junto a v, misma ruta
                        const long long rem = (long long)I.d(pu, u) + I.d(u, nu) - I.d(pu, nu);
                        long long a = (long long)I.d(v, u) + I.d(u, nv) - I.d(v, nv) - rem;
                        long long b = (long long)I.d(pv, u) + I.d(u, v) - I.d(pv, v) - rem;
                        if (std::min(a, b) < 0) {
                            int p = a <= b ? iv + 1 : iv;
                            na = A; na.erase(na.begin() + iu);
                            if (p > iu) --p;
                            na.insert(na.begin() + p, u);
                            if (route_ok(I, na)) { touch(ru); S.rt[ru].swap(na); done = true; }
                        }
                    }
                    if (done) {
                        const bool eA = S.rt[ru].empty(), eB = S.rt[rv].empty();
                        S.reindex(ru); if (rv != ru) S.reindex(rv);
                        if (eA) --S.nonEmpty;
                        if (eB && rv != ru) --S.nonEmpty;
                        ++applied; ++h7Applied;
                        push(u); push(v); push(pu); push(nu); push(pv); push(nv);
                        break;
                    }
                }
            }
            for (int v : lsq) inq[v] = 0;
        }

        // --- aceptar (recocido) ---
        long long oldD = 0, newD = 0;
        for (const auto& sv : saved) { oldD += rdist(I, sv.r); newD += rdist(I, S.rt[sv.ri]); }
        long long delta = newD - oldD;
        long long pen = P * ((long long)pool.size() - (long long)oldPool.size());
        if (delta == 0 && !kickIt) {
            ++zeroDelta;
            bool same = true;
            for (const auto& sv : saved) if (sv.r != S.rt[sv.ri]) { same = false; break; }
            if (same) ++identical;
        }
        if (kickIt) { kickPending = false; ++kicks; lastKickT = now_s(); }
        if (kickIt || (double)(delta + pen) < -T * std::log(U() + 1e-300)) {
            curDist += delta; ++accepted;
            if (reState == 2 && curDist < reMinCur) reMinCur = curDist;
            if (pool.empty() && curDist < bestDist) {
                snapshotUpTo(now_s());
                bestDist = curDist; best = S.rt; ++improved;
                lastImpT = now_s();
            }
        } else { restore(); pool = oldPool; }
    }
    snapshotUpTo(1e300);
    stats[0] = iters; stats[1] = accepted; stats[2] = improved; stats[3] = fails; stats[4] = h7Applied;
    stats[5] = reTried; stats[6] = reKept; stats[7] = reFails;
    stats[8] = kicks; stats[9] = kickFails; stats[10] = zeroDelta; stats[11] = identical;
    {
        long long orphans = 0;
        for (size_t ri = 0; ri < S.rt.size(); ++ri)
            for (size_t p = 0; p < S.rt[ri].size(); ++p) {
                int v = S.rt[ri][p];
                if (S.routeOf[v] != (int)ri || S.posOf[v] != (int)p) ++orphans;
            }
        stats[12] = orphans;
    }
    for (int k = 0; k < ncuts; ++k) {
        int* o = out + (size_t)k * out_stride; int w = 0;
        for (auto& r : snaps[k]) {
            if (r.empty()) continue;
            for (int v : r) { if (w >= out_stride - 2) return -2; o[w++] = v; }
            o[w++] = -1;
        }
        o[w] = -2;
    }
    return 0;
}

}  // extern "C"
