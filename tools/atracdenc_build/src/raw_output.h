// LSW2 modding build: headerless output (frames back to back), for "--container raw" / *.raw.
#pragma once
#include "compressed_io.h"
#include <cstdio>
#include <stdexcept>
class TRawOutput : public ICompressedOutput {
    FILE* F; size_t Ch;
public:
    TRawOutput(const std::string& fn, size_t ch) : F(fopen(fn.c_str(), "wb")), Ch(ch) { if (!F) throw std::runtime_error("cannot create " + fn); }
    ~TRawOutput() override { fclose(F); }
    void WriteFrame(std::vector<char> data) override { fwrite(data.data(), 1, data.size(), F); }
    std::string GetName() const override { return "raw"; }
    size_t GetChannelNum() const override { return Ch; }
};
#include <cstdlib>
inline uint16_t At3pFrameSz() {   // AT3P_FRAMESZ env (bytes per ATRAC3plus frame), default 2048 as upstream
    const char* e = getenv("AT3P_FRAMESZ"); int v = e ? atoi(e) : 0;
    return (v >= 8 && v <= 8192 && v % 8 == 0) ? (uint16_t)v : 2048;
}
