// LSW2 modding build: plain RIFF/WAVE 16-bit PCM file reader (replaces the Media Foundation reader, which needs ATL/MSVC).
#include "wav.h"
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

class TPCMIOWavFile : public IPCMProviderImpl {
public:
    explicit TPCMIOWavFile(const std::string& path) {
        F_ = fopen(path.c_str(), "rb");
        if (!F_) throw std::runtime_error("cannot open " + path);
        char hdr[12];
        if (fread(hdr, 1, 12, F_) != 12 || memcmp(hdr, "RIFF", 4) || memcmp(hdr + 8, "WAVE", 4))
            throw std::runtime_error("not a RIFF/WAVE file: " + path);
        bool fmtOk = false;
        for (;;) {
            char ch[8];
            if (fread(ch, 1, 8, F_) != 8) throw std::runtime_error("no data chunk");
            uint32_t n; memcpy(&n, ch + 4, 4);
            if (!memcmp(ch, "fmt ", 4)) {
                std::vector<unsigned char> f(n);
                if (fread(f.data(), 1, n, F_) != n) throw std::runtime_error("short fmt");
                uint16_t tag, chn, bits; uint32_t rate;
                memcpy(&tag, &f[0], 2); memcpy(&chn, &f[2], 2); memcpy(&rate, &f[4], 4); memcpy(&bits, &f[14], 2);
                if ((tag != 1 && tag != 0xFFFE) || bits != 16) throw std::runtime_error("need 16-bit PCM");
                if (chn != 1 && chn != 2) throw std::runtime_error("need 1 or 2 channels");
                Channels_ = chn; Rate_ = rate; fmtOk = true;
                if (n & 1) fseek(F_, 1, SEEK_CUR);
            } else if (!memcmp(ch, "data", 4)) {
                if (!fmtOk) throw std::runtime_error("data before fmt");
                Total_ = n / (2 * Channels_);
                break;
            } else {
                fseek(F_, n + (n & 1), SEEK_CUR);
            }
        }
    }
    ~TPCMIOWavFile() override { if (F_) fclose(F_); }
    size_t GetChannelsNum() const override { return Channels_; }
    size_t GetSampleRate() const override { return Rate_; }
    size_t GetTotalSamples() const override { return Total_; }
    size_t Read(TPCMBuffer& buf, size_t sz) override {
        size_t left = Total_ - Pos_;
        if (sz > left) sz = left;
        Buf_.resize(sz * Channels_);
        size_t got = fread(Buf_.data(), 2 * Channels_, sz, F_);
        for (size_t i = 0; i < got; i++)
            for (size_t c = 0; c < Channels_; c++)
                *(buf[i] + c) = Buf_[i * Channels_ + c] / (float)32768.0;
        Pos_ += got;
        return got;
    }
    size_t Write(const TPCMBuffer&, size_t) override { throw std::runtime_error("writing PCM is not supported in this build"); }
private:
    FILE* F_ = nullptr;
    size_t Channels_ = 2, Rate_ = 44100, Total_ = 0, Pos_ = 0;
    std::vector<int16_t> Buf_;
};

IPCMProviderImpl* CreatePCMIOReadImpl(const std::string& path) { return new TPCMIOWavFile(path); }
IPCMProviderImpl* CreatePCMIOWriteImpl(const std::string&, int, int) { throw std::runtime_error("decode output is not supported in this build"); }
