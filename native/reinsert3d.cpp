// Lattimex. Propuestas de ruteo para piezas largas con descarga trasera.
// El llamador vuelve a empacar y verificar el plan completo antes de usarlo.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <random>
#include <vector>
#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

namespace {
using Clock=std::chrono::steady_clock;
using Seq=std::vector<int>;
constexpr double eps=1e-7;
struct Box { double l,w,h; bool top,fragile; };
struct Pile { Box last; double h,w; };
struct Unit { double L,W,H,kg,vol,start; };
struct Node { double early,late,svc,kg,vol; std::vector<Box> boxes; };
struct Plan { std::vector<Seq> routes; Seq left; double cost=0; };

struct Solver {
    int n,k;
    bool exact;
    const double *d,*t;
    std::mt19937 gen;
    Clock::time_point end;
    std::vector<Unit> fleet;
    std::vector<Node> nodes;
    double scale=0;
    int trials=0, iterations=0;
    bool expired() const { return Clock::now()>=end; }
    double rand01() { return std::generate_canonical<double,32>(gen); }
    int pick(int count) { return int(gen()%count); }

    // Límite de búsqueda por ruta. El fallo de este constructor nunca es una
    // prueba de imposibilidad. Las pilas no tienen una anchura prefijada.
    bool piles(const Unit &v, const Box **items, int m, Pile *p, int count, double used, int &fuel) {
        if (!m) return true;
        if (--fuel<0) return false;
        const Box &b=**items;
        for (int j=0; j<count; ++j) {
            Pile old=p[j];
            if (!old.last.top || (old.last.fragile && !b.fragile) || old.h+b.h>v.H+eps) continue;
            if (std::min(b.l,old.last.l)*std::min(b.w,old.last.w)<0.75*b.l*b.w) continue;
            double delta=std::max(0.,b.w-old.w);
            if (used+delta>v.W+eps) continue;
            p[j]={b,old.h+b.h,old.w+delta};
            if (piles(v,items+1,m-1,p,count,used+delta,fuel)) return true;
            p[j]=old;
        }
        if (used+b.w>v.W+eps) return false;
        p[count]={b,b.h,b.w};
        return piles(v,items+1,m-1,p,count+1,used+b.w,fuel);
    }

    bool possible(int vi,const Seq &r) {
        ++trials;
        const Unit &v=fleet[vi];
        double kg=0,vol=0,time=v.start,unstackable=0;
        int prev=0,m=0;
        const Box *items[96];
        for (int c:r) {
            const Node &a=nodes[c];
            time=std::max(a.early,time+t[prev*n+c]);
            if (time>a.late || (kg+=a.kg)>v.kg+eps || (vol+=a.vol)>v.vol+eps) return false;
            time+=a.svc;
            prev=c;
        }
        if (time+t[prev*n]>nodes[0].late) return false;
        for (auto it=r.rbegin();it!=r.rend();++it) {
            for (const auto &b:nodes[*it].boxes) {
                if (m>=96 || b.l>v.L || b.w>v.W || b.h>v.H) return false;
                if (!b.top && (unstackable+=b.w)>v.W+eps) return false;
                items[m++]=&b;
            }
        }
        Pile p[96];
        int fuel=96;
        return piles(v,items,m,p,0,0,fuel);
    }

    double length(const Seq &r) const {
        int x=0;
        double dist=0;
        for (int c:r) {dist+=d[x*n+c];x=c;}
        return dist+d[x*n];
    }

    // Comparar inserciones factibles. Volver a intentar pedidos difíciles en
    // primer lugar tras quitar una parte del reparto.
    bool insert(Plan &p,int c,double noise) {
        int best=-1,at=0;
        double cost=1e100;
        for(int v=0;v<k;++v) {
            auto &r=p.routes[v];
            for(int i=0;i<=(int)r.size();++i) {
                int a=i?r[i-1]:0,b=i<(int)r.size()?r[i]:0;
                double z=d[a*n+c]+d[c*n+b]-d[a*n+b]+noise*rand01();
                if (exact && r.empty()) z-=5*scale;
                if (z>=cost) continue;
                r.insert(r.begin()+i,c);
                if (possible(v,r)) {best=v;at=i;cost=z;}
                r.erase(r.begin()+i);
            }
        }
        if(best<0) return false;
        auto &target=p.routes[best];
        target.insert(target.begin()+at,c);
        return true;
    }

    // Intercambio con expulsión. No aceptar la ruta reducida sin comprobar
    // de nuevo ventanas, apoyo y descarga en el orden resultante.
    bool eject(Plan &p,int &c,const std::vector<int>& penalty) {
        int best=-1,who=0;
        double cost=1e100;
        Seq save;
        for(int v=0;v<k;++v) {
            Seq r=p.routes[v];
            for(int i=0;i<(int)r.size();++i) {
                int a=r[i];
                r.erase(r.begin()+i);
                for(int j=0;j<=(int)r.size();++j) {
                    r.insert(r.begin()+j,c);
                    if (possible(v,r)) {
                        double z=length(r)-length(p.routes[v])+scale*(rand01()+.15*penalty[a]);
                        if(z<cost) {best=v;who=a;cost=z;save=r;}
                    }
                    r.erase(r.begin()+j);
                }
                r.insert(r.begin()+i,a);
            }
        }
        if(best<0) return false;
        p.routes[best]=save;
        c=who;
        return true;
    }

    void remove(Plan &p,int center,int count) {
        std::vector<std::pair<double,int>> rank;
        const int mode=pick(3);
        for (auto &r:p.routes) for (int c:r) {
            double z=mode==0 ? d[c*n+center]+d[center*n+c] :
                     mode==1 ? std::abs(nodes[center].late-nodes[c].late) : 1.;
            rank.emplace_back((.15+rand01())*z,c);
        }
        std::sort(rank.begin(),rank.end());
        std::vector<bool> out(n);
        for (int i=0;i<std::min(count,int(rank.size()));i++) out[rank[i].second]=true;
        for (int v=0;v<k;++v) {
            Seq &r=p.routes[v];
            auto it=std::remove_if(r.begin(),r.end(),[&](int c){if(out[c])p.left.push_back(c);return out[c];});
            r.erase(it,r.end());
            if (!r.empty() && !possible(v,r)) {
                p.left.insert(p.left.end(),r.begin(),r.end());
                r.clear();
            }
        }
    }

    int violations(const Plan &p) const {
        int count=int(p.left.size());
        if(exact) for(const auto &r:p.routes) count+=r.empty();
        return count;
    }

    bool solve(int *out) {
        Plan empty;
        empty.routes.resize(k);
        std::vector<int> choices(n),penalty(n);
        for(int c=1;c<n;++c) {
            empty.left.push_back(c);
            for(int v=0;v<k;++v) choices[c]+=possible(v,Seq{c});
            scale+=d[c];
        }
        scale=std::max(1.,scale/(n-1));
        Plan current=empty,best=empty;
        int found=-1;
        for(;iterations<30000 && !expired();++iterations) {
            if(found>=0 && iterations>=found+120) break;
            Plan next=iterations%61==0 ? empty : (pick(4)==0?best:current);
            int center=next.left.empty()?1+pick(n-1):next.left[pick(int(next.left.size()))];
            remove(next,center,2+pick(std::max(2,n/3)));
            std::vector<std::pair<double,int>> order;
            int mode=pick(4);
            for(int c:next.left) {
                double key=mode==0?nodes[c].late/600.:mode==1?-nodes[c].vol/fleet[0].vol:mode==2?choices[c]:0.;
                order.emplace_back(key+rand01()-.15*penalty[c],c);
            }
            next.left.clear();
            std::sort(order.begin(),order.end());
            double noise=scale*rand01()*(found<0?.45:.05);
            for(auto entry:order) {
                if(expired()) break;
                int c=entry.second;
                if(!insert(next,c,noise)) next.left.push_back(c);
            }
            if(expired()) break;
            if(!next.left.empty() && next.left.size()<=4) {
                for(int h=0;h<6 && !next.left.empty() && !expired();++h) {
                    int &c=next.left.back();
                    if(insert(next,c,noise)) {next.left.pop_back();continue;}
                    penalty[c]=std::min(30,penalty[c]+1);
                    if(!eject(next,c,penalty)) break;
                }
            }
            next.cost=0;
            for(auto &r:next.routes) next.cost+=length(r);
            int d1=violations(next),d0=violations(current);
            if(d1<violations(best) || (d1==violations(best) && next.cost<best.cost)) {
                best=next;
                if(!d1 && found<0) found=iterations;
            }
            if(d1<d0 || (d1==d0 && (next.cost<current.cost || rand01()<.45)) ||
               (d1==d0+1 && rand01()<.07)) current=next;
            if(iterations%31==30) for(int &v:penalty) v/=2;
        }
        if(violations(best)) return false;
        int pos=0;
        for(auto &r:best.routes) {
            for(int c:r) out[pos++]=c;
            out[pos++]=0;
        }
        return pos==n-1+k;
    }
};
}

// Entrada plana. Un cliente por índice, depósito 0, separador 0 por unidad.
extern "C" EXPORT int propose3d(int n,int k,int count,int exact,uint32_t seed,double seconds,
    const double *dist,const double *times,const double *fleet,const double *nodes,const double *items,
    int *out,int *stats) {
    if(n<2 || n>97 || k<1 || k>16 || count<1 || count>384 || !(seconds>0 && seconds<=2)) return -1;
    try {
        Solver s;
        s.n=n;s.k=k;s.exact=exact;s.gen.seed(seed);
        s.end=Clock::now()+std::chrono::microseconds(int(seconds*1e6));
        s.d=dist;s.t=times;
        for(int v=0;v<k;v++,fleet+=6)
            s.fleet.push_back({fleet[0],fleet[1],fleet[2],fleet[3],fleet[4],fleet[5]});
        for(int i=0;i<n;i++,nodes+=5)
            s.nodes.push_back({nodes[0],nodes[1],nodes[2],nodes[3],nodes[4],{}});
        for(int i=0;i<count;i++,items+=6) {
            if(!(items[0]>=1 && items[0]<n)) return -1;
            s.nodes[int(items[0])].boxes.push_back({items[1],items[2],items[3],items[4]!=0,items[5]!=0});
        }
        for(auto &nd:s.nodes)
            std::stable_sort(nd.boxes.begin(),nd.boxes.end(),[](const Box &a,const Box &b){
                return a.top!=b.top?a.top>b.top:a.l*a.w>b.l*b.w;});
        bool ok=s.solve(out);
        stats[0]=s.iterations;stats[1]=s.trials;
        return ok?1:0;
    } catch(...) {return -1;}
}
