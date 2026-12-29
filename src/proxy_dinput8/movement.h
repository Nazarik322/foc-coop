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
    // Hold enough samples when a teammate stops to wait. Ordinary moves
    // still require a destination younger than 2.4 s.
    static constexpr unsigned capacity=128;
    Point samples[capacity];
    unsigned head, count, lastMove;
    bool moved;
    const Point& at(unsigned back) const { return samples[(head-1-back)%capacity]; }
    bool cooling(unsigned now) const { return moved && now-lastMove<6000; }
    void resetAfterMove(unsigned now) { count=0; moved=true; lastMove=now; }
    // A height discontinuity invalidates landing points, yet can be a
    // continuous fast fall. False means even motion timers must restart.
    bool sample(const float* p, unsigned now) {
        if (!Valid(p)) { count=0; return false; }
        bool continuous=true;
        if (count) {
            unsigned elapsed=now-at(0).at;
            const float* q=at(0).xyz;
            if (elapsed>500 || std::fabs(q[0]-p[0])>900 || std::fabs(q[1]-p[1])>900) {
                count=0;continuous=false;
            } else if(std::fabs(q[2]-p[2])>200) count=0;
            else if (elapsed<100) return true;
        }
        Point& next=samples[head++ % capacity];
        std::memcpy(next.xyz,p,sizeof(next.xyz)); next.at=now;
        if (count<capacity) ++count;
        return continuous;
    }
    bool stable(const float* p, unsigned now) const {
        if (!count || !Valid(p) || now-at(0).at>400) return false;
        for (unsigned i=0; i<count; ++i) {
            if (std::fabs(at(i).xyz[2]-p[2])>65) return false;
            if (now-at(i).at>=600) return true;
        }
        return false;
    }
    // Visit each candidate at most once, even if a long wait left dozens
    // of identical blocked points. The caller must not mutate this trail.
    struct Search { unsigned index, horizon; };
    Search search(const float* p, unsigned now, bool allowWaiting) const {
        if (!stable(p,now)) return {count,0};
        // A stopped leader can outwait the fall detector or a scripted input
        // lock. Only extend the age of the final approach while they remain
        // still, without a gap, jump or barrier in the recording.
        unsigned held=0;
        if (allowWaiting) for (unsigned i=0;i<count;i++) {
            const Point& q=at(i);
            float dx=q.xyz[0]-p[0], dy=q.xyz[1]-p[1];
            if (dx*dx+dy*dy>96*96 || std::fabs(q.xyz[2]-p[2])>45.f) break;
            held=now-q.at;
        }
        return {0,held>6600?9000:held+2400};
    }
    bool next(Search& cursor,const float* p,unsigned now,float* out,unsigned* sampled=nullptr) const {
        while (cursor.index+1<count) {
            const Point& current=at(cursor.index++);
            if (now-current.at>cursor.horizon) break;
            const float* q=current.xyz;
            float x=q[0]-p[0], y=q[1]-p[1], r=x*x+y*y;
            if (std::fabs(q[2]-p[2])>65) break;
            if (r>=320*320 && r<=1000*1000 && std::fabs(at(cursor.index).xyz[2]-q[2])<=45) {
                if (sampled) *sampled=current.at;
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
