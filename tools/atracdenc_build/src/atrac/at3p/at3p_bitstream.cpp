/*
 * This file is part of AtracDEnc.
 *
 * AtracDEnc is free software; you can redistribute it and/or
 * modify it under the terms of the GNU Lesser General Public
 * License as published by the Free Software Foundation; either
 * version 2.1 of the License, or (at your option) any later version.
 *
 * AtracDEnc is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
 * Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public
 * License along with AtracDEnc; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA
 */

#include "at3p_bitstream_impl.h"
#include "at3p_bitstream.h"
#include "at3p_gha.h"
#include "at3p_tables.h"
#include <env.h>
#include <util.h>

#include "ff/atrac3plus_data.h"

#include <iostream>
#include <limits>
#include <memory>

namespace NAtracDEnc {

using namespace NAt3p;
using std::vector;
using std::make_pair;
using std::pair;

static THuffTables HuffTabs;

TTonePackResult CreateFreqBitPack(const TAt3PGhaData::TWaveParam* const param, int len)
{
    const int MaxBits = 10;

    int bits[2] = {MaxBits, MaxBits};

    std::vector<TTonePackResult::TEntry> res[2];
    res[0].reserve(len);
    res[1].reserve(len);

    // try ascending order
    {
        auto& t = res[0];
        uint16_t prevFreqIndex = param->FreqIndex & 1023;
        t.emplace_back(TTonePackResult::TEntry{prevFreqIndex, MaxBits});

        for (int i = 1; i < len; i++) {
            uint16_t curFreqIndex = param[i].FreqIndex & 1023;
            if (prevFreqIndex < 512) {
                t.emplace_back(TTonePackResult::TEntry{curFreqIndex, MaxBits});
                bits[0] += MaxBits;
            } else {
                uint16_t b = GetFirstSetBit(1023 - prevFreqIndex) + 1;
                uint16_t code = curFreqIndex - (1024 - (1 << b));
                t.emplace_back(TTonePackResult::TEntry{code, b});
                bits[0] += b;
            }
            prevFreqIndex = curFreqIndex;
        }
    }

    // try descending order
    if (len > 1) {
        auto& t = res[1];
        uint16_t prevFreqIndex = param[len - 1].FreqIndex & 1023;
        t.emplace_back(TTonePackResult::TEntry{prevFreqIndex, MaxBits});

        for (int i = len - 2; i >= 0; i--) {
            uint16_t curFreqIndex = param[i].FreqIndex & 1023;
            uint16_t b = GetFirstSetBit(prevFreqIndex) + 1;
            t.emplace_back(TTonePackResult::TEntry{curFreqIndex, b});
            bits[1] += b;
            prevFreqIndex = curFreqIndex;
        }

    }

    if (len == 1 || bits[0] < bits[1]) {
        return {res[0], bits[0], ETonePackOrder::ASC};
    } else {
        return {res[1], bits[1], ETonePackOrder::DESC};
    }
}

uint32_t TDumper::GetConsumption() const noexcept
{
    return std::accumulate(Buf.begin(), Buf.end(), 0,
        [](uint32_t acc, const std::pair<uint16_t, uint8_t>& x) noexcept -> uint32_t { return acc + x.second; });
}

IBitStreamPartEncoder::EStatus TConfigure::Encode(void* frameData, TBitAllocHandler&)
{
    TSpecFrame* frame = TSpecFrame::Cast(frameData);

    frame->WordLen.resize(frame->NumQuantUnits);

    for (size_t i = 0; i < frame->WordLen.size(); i++) {
        static uint8_t allocTable[32] = {
            7, 7, 7, 7, 7, 7, 7, 7,
            7, 7, 7, 7, 7, 7, 7, 7,
            7, 6, 6, 6, 6, 6, 6, 6,
            6, 6, 5, 5, 4, 3, 2, 1
        };
        frame->WordLen[i].first = allocTable[i];
        frame->WordLen[i].second = allocTable[i];
    }

    frame->SfIdx.resize(frame->NumQuantUnits);

    for (size_t i = 0; i < frame->SfIdx.size(); i++) {
        frame->SfIdx[i].first = frame->Chs[0].Sce.ScaledBlocks.at(i).ScaleFactorIndex;
        if (frame->Chs.size() > 1)
            frame->SfIdx[i].second = frame->Chs[1].Sce.ScaledBlocks.at(i).ScaleFactorIndex;
    }

    frame->SpecTabIdx.resize(frame->NumQuantUnits);

    Insert(frame->NumQuantUnits - 1, 5);
    Insert(0, 1); //mute flag

    frame->AllocatedBits = GetConsumption();

    return EStatus::Ok;
}

size_t FindBestWlDeltaEncode(const int8_t* delta, uint32_t sz, size_t tableStart, size_t tableEndl) noexcept {
    size_t best = 0;
    size_t consumed = std::numeric_limits<size_t>::max();
    static_assert(HuffTabs.WordLens.size() == 4, "unexpected wordlen huffman code table size");
    for (size_t i = tableStart; i <= tableEndl; i++) {
        const std::array<TVlcElement, 8>& wlTab = HuffTabs.WordLens[i];
        size_t t = 0;
        for (size_t j = 1; j < sz; j++) {
            t += wlTab[delta[j]].Len;
        }
        if (t < consumed) {
            consumed = t;
            best = i;
        }
    }

    return best;
}

void TWordLenEncoder::VlEncode(const std::array<TVlcElement, 8>& wlTab, size_t idx, size_t sz, const int8_t* data) noexcept {
    Insert(3, 2); // 0 - constant number of bits, 3 - VLC
    Insert(0, 2); // weight_idx
    Insert(0, 2); // chan->num_coded_vals = ctx->num_quant_units;

    Insert(idx, 2);
    Insert(data[0], 3);
    for (size_t i = 1; i < sz; i++) {
        Insert(wlTab[data[i]].Code,  wlTab[data[i]].Len);
    }
}

IBitStreamPartEncoder::EStatus TWordLenEncoder::Encode(void* frameData, TBitAllocHandler&) {
    auto specFrame = TSpecFrame::Cast(frameData);

    ASSERT(specFrame->WordLen.size() >= specFrame->NumQuantUnits);

    int8_t deltasCh0[32];
    //int8_t deltasCh1[32];
    int8_t interChDeltas[32];
    int8_t maxDeltaCh0 = 0;
    //int8_t maxDeltaCh1 = 0;
    int8_t maxInterChDelta;

    {
        int8_t t = specFrame->WordLen[0].second - specFrame->WordLen[0].first;
        maxInterChDelta = abs(t);
        interChDeltas[0] = t & 7;
    }

    deltasCh0[0] = specFrame->WordLen[0].first;
    //deltasCh1[0] = specFrame->WordLen[0].second;

    for (size_t i = 1; i < specFrame->NumQuantUnits; i++) {
        int8_t deltaCh0 = specFrame->WordLen[i].first - specFrame->WordLen[i-1].first;
        //int8_t deltaCh1 = specFrame->WordLen[i].second - specFrame->WordLen[i-1].second;
        int8_t t = specFrame->WordLen[i].second - specFrame->WordLen[i].first;
        //0 - 7, so only 3 bits
        maxDeltaCh0 |= abs(deltaCh0);
        //maxDeltaCh1 |= abs(deltaCh1);
        deltasCh0[i] = deltaCh0 & 7;
        //deltasCh1[i] = deltaCh1 & 7;

        maxInterChDelta |= abs(t);
        interChDeltas[i] = t & 7;
    }

    {
        size_t tableStart, tableEnd;
        if (maxDeltaCh0 >= 3) {
            tableStart = 2;
            tableEnd = 3;
        } else if (maxDeltaCh0 == 2) {
            tableStart = 1;
            tableEnd = 1;
        } else {
            tableStart = 0;
            tableEnd = 0;
        }

        const size_t idx = FindBestWlDeltaEncode(deltasCh0, specFrame->NumQuantUnits, tableStart, tableEnd);
        const std::array<TVlcElement, 8>& wlTab = HuffTabs.WordLens[idx];

        VlEncode(wlTab, idx, specFrame->NumQuantUnits, deltasCh0);
    }

    if (specFrame->Chs.size() == 2) {
        size_t tableStart, tableEnd;
        if (maxInterChDelta >= 3) {
            tableStart = 2;
            tableEnd = 3;
        } else if (maxInterChDelta == 2) {
            tableStart = 1;
            tableEnd = 1;
        } else {
            tableStart = 0;
            tableEnd = 0;
        }

        const size_t idx = FindBestWlDeltaEncode(interChDeltas, specFrame->NumQuantUnits, tableStart, tableEnd);
        const std::array<TVlcElement, 8>& wlTab = HuffTabs.WordLens[idx];

        Insert(1, 2); // 0 - constant number of bits
        Insert(0, 2); // chan->num_coded_vals = ctx->num_quant_units;

        Insert(idx, 2);
        for (size_t i = 0; i < specFrame->NumQuantUnits; i++) {
            Insert(wlTab[interChDeltas[i]].Code,  wlTab[interChDeltas[i]].Len);
        }
    }

    return EStatus::Ok;
}

IBitStreamPartEncoder::EStatus TSfIdxEncoder::Encode(void* frameData, TBitAllocHandler&) {
    auto specFrame = TSpecFrame::Cast(frameData);

    if (specFrame->SfIdx.empty()) {
        return EStatus::Ok;
    }

    for (size_t ch = 0; ch < specFrame->Chs.size(); ch++) {

        Insert(0, 2); // 0 - constant number of bits

        if (ch == 0) {
            for (size_t i = 0; i < specFrame->NumQuantUnits; i++) {
                Insert(specFrame->SfIdx[i].first, 6);
            }
        } else {
            for (size_t i = 0; i < specFrame->NumQuantUnits; i++) {
                Insert(specFrame->SfIdx[i].second, 6);
            }
        }
    }

    return EStatus::Ok;
}

void TQuantUnitsEncoder::EncodeCodeTab(bool useFullTable, size_t channels,
    size_t numQuantUnits, const std::vector<std::pair<uint8_t, uint8_t>>& specTabIdx,
    std::vector<std::pair<uint16_t, uint8_t>>& data)
{
    data.emplace_back(useFullTable, 1); // use full table

    for (size_t ch = 0; ch < channels; ch++) {

        data.emplace_back(0, 1); // table type

        data.emplace_back(0, 2); // 0 - constant number of bits

        data.emplace_back(0, 1); // num_coded_vals equal to used_quant_units

        if (ch == 0) {
            for (size_t i = 0; i < numQuantUnits; i++) {
                data.emplace_back(specTabIdx[i].first, useFullTable + 2);
            }
        } else {
            for (size_t i = 0; i < numQuantUnits; i++) {
                data.emplace_back(specTabIdx[i].second, useFullTable + 2);
            }
        }
    }
}

void TQuantUnitsEncoder::EncodeQuSpectra(const int* qspec, const size_t num_spec, const size_t idx,
    std::vector<std::pair<uint16_t, uint8_t>>& data) {
    const Atrac3pSpecCodeTab *tab = &atrac3p_spectra_tabs[idx];
    const std::array<TVlcElement, 256>& vlcTab = HuffTabs.VlcSpecs[idx];

    size_t groupSize = tab->group_size;
    size_t numCoeffs = tab->num_coeffs;
    size_t bitsCoeff = tab->bits;
    bool isSigned  = tab->is_signed;

    for (size_t pos = 0; pos < num_spec;) {
        if (groupSize != 1) {
            // TODO: Acording to FFmpeg it should be possible
            // to skip group, if all rest of coeffs is zero
            // but this should be checked with real AT3P decoder
            data.emplace_back(1, 1);
        }

        for (size_t j = 0; j < groupSize; j++) {
            uint32_t val = 0;
            int8_t signs[4] = {0};
            for (size_t i = 0; i < numCoeffs; i++) {
                int16_t t = qspec[pos++];
#ifndef NDEBUG
                {
                    uint16_t x = std::abs(t);
                    x >>= (uint16_t)(bitsCoeff - (int)isSigned);
                    ASSERT(x == 0);
                }
#endif
                if (!isSigned && t != 0) {
                    signs[i] = t > 0 ? 1 : -1;
                    if (t < 0)
                        t = -t;
                } else {
                    t = t & ((1u << (bitsCoeff)) - 1);
                }
                t <<= (bitsCoeff * i);
                val |= t;
            }

            ASSERT(val <= 255);

            const TVlcElement& el = vlcTab.at(val);

            data.emplace_back(el.Code, el.Len);
            for (size_t i = 0; i < 4; i++) {
                if (signs[i] != 0) {
                    if (signs[i] > 0) {
                        data.emplace_back(0, 1);
                    } else {
                        data.emplace_back(1, 1);
                    }
                }
            }
        }
    }
}

size_t TQuantUnitsEncoder::CountQuSpectra(const int* qspec, const size_t num_spec, const size_t idx)
{
    const Atrac3pSpecCodeTab *tab = &atrac3p_spectra_tabs[idx];
    const std::array<TVlcElement, 256>& vlcTab = HuffTabs.VlcSpecs[idx];

    const size_t numCoeffs = tab->num_coeffs;
    const uint32_t bitsCoeff = tab->bits;
    const uint32_t mask = (1u << bitsCoeff) - 1;
    const size_t groupSz = tab->group_size * numCoeffs;

    size_t bits = (tab->group_size != 1) ? (num_spec + groupSz - 1) / groupSz : 0;
    uint32_t all = 0;

    for (size_t pos = 0; pos < num_spec; pos += numCoeffs) {
        uint32_t val = 0;
        for (size_t i = 0; i < numCoeffs; i++) {
            const int t = qspec[pos + i];
            if (tab->is_signed) {
                val |= (uint32_t(t) & mask) << (bitsCoeff * i);
            } else {
                val |= uint32_t(std::abs(t)) << (bitsCoeff * i);
                bits += (t != 0);
            }
        }
        all |= val;
        bits += vlcTab[val & 255].Len;
    }
    ASSERT(all <= 255);
    return bits;
}

void TQuantUnitsEncoder::TUnit::Compute(size_t qu, uint32_t wordlen, const float* val)
{
    Mantisas.resize(TScaleTable::SpecsPerBlock[qu]);
    QuantMantisas(val, 0, Mantisas.size(), 1.0f / atrac3p_mant_tab[wordlen], false, Mantisas.data());

    Bits = std::numeric_limits<size_t>::max();
    for (size_t i = 0, tabIndex = wordlen - 1; i < 8; i++, tabIndex += 7) {
        const size_t t = CountQuSpectra(Mantisas.data(), Mantisas.size(), tabIndex);
        if (t < Bits) {
            Bits = t;
            TabIdx = i;
        }
    }
    Wordlen = wordlen;
    Ready = true;
}

static size_t GetNumPwrSpec(size_t numQuantUnits)
{
    return atrac3p_subband_to_num_powgrps[atrac3p_qu_to_subband[numQuantUnits - 1]];
}

IBitStreamPartEncoder::EStatus TQuantUnitsEncoder::Encode(void* frameData, TBitAllocHandler&)
{
    auto specFrame = TSpecFrame::Cast(frameData);
    size_t bits = 0;

    NumChannels = specFrame->Chs.size();
    NumQuantUnits = specFrame->NumQuantUnits;

    for (size_t ch = 0; ch < NumChannels; ch++) {
        const auto& scaledBlocks = specFrame->Chs.at(ch).Sce.ScaledBlocks;

        for (size_t qu = 0; qu < NumQuantUnits; qu++) {
            const uint32_t len = (ch == 0) ?
                specFrame->WordLen.at(qu).first :
                specFrame->WordLen.at(qu).second;

            TUnit& unit = Units[ch][qu];
            if (!unit.Ready || unit.Wordlen != len) {
                unit.Compute(qu, len, scaledBlocks.at(qu).Values.data());
            }
            bits += unit.Bits;

            if (ch == 0) {
                specFrame->SpecTabIdx[qu].first = unit.TabIdx;
            } else {
                specFrame->SpecTabIdx[qu].second = unit.TabIdx;
            }
        }
        bits += GetNumPwrSpec(NumQuantUnits) * 4;
    }

    SpecTabIdx = specFrame->SpecTabIdx;
    BitsUsed = bits + 1 + NumChannels * (4 + NumQuantUnits * 3); // see EncodeCodeTab

    return EStatus::Ok;
}

void TQuantUnitsEncoder::Dump(NBitStream::TBitStream& bs)
{
    std::vector<std::pair<uint16_t, uint8_t>> data;

    EncodeCodeTab(true, NumChannels, NumQuantUnits, SpecTabIdx, data);

    for (size_t ch = 0; ch < NumChannels; ch++) {
        for (size_t qu = 0; qu < NumQuantUnits; qu++) {
            const TUnit& unit = Units[ch][qu];
            EncodeQuSpectra(unit.Mantisas.data(), unit.Mantisas.size(), unit.TabIdx * 7 + unit.Wordlen - 1, data);
        }
        if (true /*frame.NumUsedQuantUnits > 2*/) {
            data.insert(data.end(), GetNumPwrSpec(NumQuantUnits), {15, 4});
        }
    }

    uint32_t bits = 0;
    for (const auto& x : data) {
        bs.Write(x.first, x.second);
        bits += x.second;
    }
    ASSERT(bits == BitsUsed);

    // the next frame starts over
    for (auto& ch : Units) {
        for (auto& unit : ch) {
            unit.Ready = false;
        }
    }
    BitsUsed = 0;
}

static std::vector<IBitStreamPartEncoder::TPtr> CreateEncParts()
{
    vector<IBitStreamPartEncoder::TPtr> parts;
    parts.emplace_back(new TConfigure());
    parts.emplace_back(new TWordLenEncoder());
    parts.emplace_back(new TSfIdxEncoder());
    parts.emplace_back(new TQuantUnitsEncoder());
    parts.emplace_back(new TTonalComponentEncoder());

    return parts;
}

TAt3PBitStream::TAt3PBitStream(ICompressedOutput* container, uint16_t frameSz)
    : Container(container)
    , Encoder(CreateEncParts())
    , FrameSzToAllocBits((uint32_t)frameSz * 8 - 3) //Size of frame in bits for allocation. 3 bits is start bit and channel configuration
    , FrameSz(frameSz)
{
    NEnv::SetRoundFloat();
}

void TTonalComponentEncoder::WriteSubbandFlags(const bool* flags, size_t numFlags)
{

    size_t sum = 0;
    for (size_t i = 0; i < numFlags; i++) {
        sum += (uint32_t)flags[i];
    }

    if (sum == 0) {
        Insert(0, 1);
    } else if (sum == numFlags) {
        Insert(1, 1);
        Insert(0, 1);
    } else {
        Insert(1, 1);
        Insert(1, 1);
        for (size_t i = 0; i < numFlags; i++) {
           Insert(flags[i], 1);
        }
    }
}

void TTonalComponentEncoder::WriteTonalBlock(size_t channels, const TAt3PGhaData* tonalBlock)
{
    //GHA amplidude mode 1
    Insert(1, 1);

    //Num tone bands
    const TVlcElement& tbHuff = HuffTabs.NumToneBands[tonalBlock->NumToneBands - 1];
    Insert(tbHuff.Code, tbHuff.Len);

    if (channels == 2) {
        WriteSubbandFlags(tonalBlock->ToneSharing, tonalBlock->NumToneBands);
        WriteSubbandFlags(&tonalBlock->SecondIsLeader, 1);
        Insert(0, 1);
    }

    for (size_t ch = 0; ch < channels; ch++) {
        if (ch) {
            // each channel has own envelope
            Insert(0, 1);
        }
        // Envelope data
        for (int i = 0; i < tonalBlock->NumToneBands; i++) {
            if (ch && tonalBlock->ToneSharing[i]) {
                continue;
            }

            const auto envelope = tonalBlock->GetEnvelope(ch, i);

            if (envelope.first != TAt3PGhaData::EMPTY_POINT) {
                // start point present
                Insert(1, 1);
                Insert(envelope.first, 5);
            } else {
                Insert(0, 1);
            }

            if (envelope.second != TAt3PGhaData::EMPTY_POINT) {
                // stop point present
                Insert(1, 1);
                Insert(envelope.second, 5);
            } else {
                Insert(0, 1);
            }
        }

        // Num waves
        int mode = 0; //TODO: Calc mode
        Insert(mode, ch + 1);
        for (int i = 0; i < tonalBlock->NumToneBands; i++) {
            if (ch && tonalBlock->ToneSharing[i]) {
                continue;
            }
            Insert(tonalBlock->GetNumWaves(ch, i), 4);
        }
        // Tones freq
        if (ch) {
            // 0 - independed
            // 1 - delta to leader
            Insert(0, 1);
        }

        for (int i = 0; i < tonalBlock->NumToneBands; i++) {
            if (ch && tonalBlock->ToneSharing[i]) {
                continue;
            }

            auto numWaves = tonalBlock->GetNumWaves(ch, i);
            if (numWaves == 0) {
                continue;
            }

            const auto w = tonalBlock->GetWaves(ch, i);
            const auto pkt = CreateFreqBitPack(w.first, w.second);

            if (numWaves > 1) {
                Insert(static_cast<bool>(pkt.Order), 1);
            }

            for (const auto& d : pkt.Data) {
                Insert(d.Code, d.Bits);
            }
        }

        // Amplitude
        mode = 0; //TODO: Calc mode
        Insert(mode, ch + 1);

        for (int i = 0; i < tonalBlock->NumToneBands; i++) {
            if (ch && tonalBlock->ToneSharing[i]) {
                continue;
            }

            auto numWaves = tonalBlock->GetNumWaves(ch, i);
            if (numWaves == 0) {
                continue;
            }

            const auto w = tonalBlock->GetWaves(ch, i);
            for (size_t j = 0; j < numWaves; j++) {
                Insert(w.first[j].AmpSf, 6);
            }
        }

        // Phase
        for (int i = 0; i < tonalBlock->NumToneBands; i++) {
            if (ch && tonalBlock->ToneSharing[i]) {
                continue;
            }

            auto numWaves = tonalBlock->GetNumWaves(ch, i);
            if (numWaves == 0) {
                continue;
            }

            const auto w = tonalBlock->GetWaves(ch, i);
            for (size_t j = 0; j < w.second; j++) {
                Insert(w.first[j].PhaseIndex, 5);
            }
        }
    }
}

IBitStreamPartEncoder::EStatus TTonalComponentEncoder::CheckFrameDone(TSpecFrame* frame, TBitAllocHandler& ba) noexcept
{
    uint32_t totalConsumption = BitsUsed + ba.GetCurGlobalConsumption();

    if (totalConsumption > frame->SizeBits) {
        if (frame->NumQuantUnits == 32) {
            frame->NumQuantUnits = 28;
        } else {
            frame->NumQuantUnits--;
        }
        return EStatus::Repeat;
    }
    return EStatus::Ok;
}

IBitStreamPartEncoder::EStatus TTonalComponentEncoder::Encode(void* frameData, TBitAllocHandler& ba)
{
    auto specFrame = TSpecFrame::Cast(frameData);
    auto tonalBlock = specFrame->TonalBlock;

    // Check tonal component already encoded
    if (BitsUsed != 0) {
        if (tonalBlock && tonalBlock->NumToneBands > specFrame->NumQuantUnits) {
            std::cerr << "TODO" << std::endl;
            abort();
        }
        return CheckFrameDone(specFrame, ba);
    }

    const size_t chNum = specFrame->Chs.size();

    if (chNum == 2) {
        Insert(0, 2); //swap_channels and negate_coeffs
    }

    for (size_t ch = 0; ch < chNum; ch++) {
        TAt3pMDCTWin winType = specFrame->Chs[ch].Sce.SubbandInfo.Win;
        uint8_t sbNum = atrac3p_qu_to_subband[specFrame->NumQuantUnits - 1] + 1;
        if (winType.IsAllSine()) {
            Insert(0, 1);
        } else if (winType.IsAllSteep(sbNum)) {
            Insert(1, 1);
            Insert(0, 1);
        } else {
            Insert(1, 1);
            Insert(1, 1);
            for (size_t i = 0; i < sbNum; i++) {
                Insert(winType.IsSbSteep(i), 1);
            }
        }
    }

    for (size_t ch = 0; ch < chNum; ch++) {
        Insert(0, 1); //gain comp
    }

    if (tonalBlock && tonalBlock->NumToneBands) {
        Insert(1, 1);
        WriteTonalBlock(chNum, tonalBlock);
    } else {
        Insert(0, 1);
    }

    Insert(0, 1); // no noise info
    // Terminator
    Insert(3, 2);

    BitsUsed = GetConsumption();

    return CheckFrameDone(specFrame, ba);
}

void TAt3PBitStream::WriteFrame(int channels, const TAt3PGhaData* tonalBlock, const std::vector<TSingleChannelElement>& sces)
{
    NBitStream::TBitStream bitStream;
    // First bit must be zero
    bitStream.Write(0, 1);
    // Channel block type
    // 0 - MONO block
    // 1 - STEREO block
    // 2 - Nobody know
    bitStream.Write(channels - 1, 2);

    const uint32_t initialNumQuantUnits = 32;

    TSpecFrame frame(FrameSzToAllocBits, initialNumQuantUnits, channels, tonalBlock, sces);

    Encoder.Do(&frame, bitStream);

    std::vector<char> buf = bitStream.GetBytes();

    ASSERT(bitStream.GetSizeInBits() <= FrameSz * 8);

    buf.resize(FrameSz);
    Container->WriteFrame(buf);
}

}
