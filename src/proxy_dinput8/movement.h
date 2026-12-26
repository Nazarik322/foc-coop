#pragma once
#include <cmath>
#include <cstring>

namespace Movement {
inline bool Valid(const float* v) {
    for (int i=0; i<3; ++i) if (!std::isfinite(v[i]) || std::fabs(v[i])>10000000.f) return false;
    return true;
}
struct Trail {
    struct Point { float xyz[3]; unsigned at; };
    Point samples[32];
    unsigned head, count, lastMove;
    bool moved;
    const Point& at(unsigned back) const { return samples[(head-1-back)%32]; }
    bool cooling(unsigned now) const { return moved && now-lastMove<6000; }
    void resetAfterMove(unsigned now) { count=0; moved=true; lastMove=now; }
    void sample(const float* p, unsigned now) {
        if (!Valid(p)) { count=0; return; }
        if (count) {
            unsigned elapsed=now-at(0).at;
            if (elapsed<100) return;
            const float* q=at(0).xyz;
            if (elapsed>500 || std::fabs(q[2]-p[2])>200 ||
                std::fabs(q[0]-p[0])>900 || std::fabs(q[1]-p[1])>900) count=0;
        }
        Point& next=samples[head++ % 32];
        std::memcpy(next.xyz,p,sizeof(next.xyz)); next.at=now;
        if (count<32) ++count;
    }
    bool stable(const float* p, unsigned now) const {
        if (!count || !Valid(p) || now-at(0).at>400) return false;
        for (unsigned i=0; i<count; ++i) {
            if (std::fabs(at(i).xyz[2]-p[2])>65) return false;
            if (now-at(i).at>=600) return true;
        }
        return false;
    }
    // Prefer a point the anchor actually occupied on the same elevation.
    bool previous(const float* p, unsigned now, float* out, unsigned skip=0) const {
        if (!stable(p,now)) return false;
        for (unsigned i=0; i<count && now-at(i).at<=2400; ++i) {
            const float* q=at(i).xyz;
            float x=q[0]-p[0], y=q[1]-p[1], r=x*x+y*y;
            if (std::fabs(q[2]-p[2])>65) break;
            if (r>=320*320 && r<=1000*1000 && i+1<count && std::fabs(at(i+1).xyz[2]-q[2])<=45 ) {
                if (skip) { --skip; continue; }
                std::memcpy(out,q,3*sizeof(float)); out[2]+=20; return true;
            }
        }
        return false;
    }
};
struct Drift {
    unsigned first, last, reports;
    bool sustained(unsigned stamp, bool diverged) {
        if (!diverged) { reports=0; return false; }
        if (reports && stamp==last) return false;
        if (!reports || stamp-last>800) { first=stamp; reports=0; }
        last=stamp;
        ++reports;
        if (reports<5 || stamp-first<2000) return false;
        reports=0; return true;
    }
};
}
