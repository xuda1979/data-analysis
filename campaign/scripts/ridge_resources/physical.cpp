// Adapted from ridge_global/physical.cpp for variable commodity panels.
// Mark physical shares and accrue P&L on the carried positions independently.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace {
using Shares = std::int64_t;
}  // namespace

extern "C" int physical(int days, int width, const double* closes,
                        const double* weights,
                        const double* income, const int* paid, const int* wait,
                        const int* split_days, double fee, double band, double initial,
                        double* results, Shares* sent, Shares* filled) {
    const int split = split_days[0];
    const int oil = split_days[1], gas1 = split_days[2], gas2 = split_days[3];
    const bool energy = width == 20;
    if (days != 2427 || (width != 17 && width != 18 && !energy) ||
        split <= 0 || split >= days ||
        !(0 < gas1 && gas1 < oil && oil < split && split < gas2 && gas2 < days))
        return -7;
    std::vector<Shares> lot(width, 1);
    if (energy) lot[18] = lot[19] = 16;
    std::vector<Shares> held(width, 0), orders(width);
    std::vector<double> mark(width), ceiling(width);
    std::vector<double> release(days + 5, 0.);
    double equity = initial, available = initial;
    for (int i = 0; i < days; ++i) {
        // The history expresses a pre-split SMH share as two adjusted units.
        // Double the carried shares before computing split-day entitlements.
        if (i == split) held[0] *= 2;
        // An oil lot is two final shares, a gas lot one. Neither allows cash in lieu.
        if (energy && (i == oil || i == gas1 || i == gas2)) {
            const int asset = i == oil ? 18 : 19;
            const Shares ratio = i == oil ? 8 : 4;
            if (held[asset] % ratio || lot[asset] % ratio) return -9;
            held[asset] /= ratio;
            lot[asset] /= ratio;
        }
        available += release[i];
        const bool final = (i + 1 == days);
        double pnl = 0., reserve = 0., changes = 0.;
        for (int j = 0; j < width; ++j) {
            const int k = i * width + j;
            // Convert both close observations to today's physical share basis.
            double units = (j == 0 && i < split) ? 2. : 1.;
            if (j == 18) units = i < oil ? 1. / 8. : 1.;
            if (j == 19) units = i < gas1 ? 1. / 16. : (i < gas2 ? 1. / 4. : 1.);
            if (j >= 18 && income[k] != 0.) return -10;
            const double prev = closes[k] * units;
            mark[j] = closes[k + width] * units;
            const double due = held[j] * (income[k] * units);
            pnl += held[j] * (mark[j] - prev) + due;
            if (due > 0. && paid[k] < days) {
                if (paid[k] <= i) return -1;
                release[paid[k]] += due;
            }
            const double size = weights[k] * equity / prev;
            if (!std::isfinite(size) || size < 0. || size >= 1.e17) return -2;
            if (held[j] % lot[j]) return -11;
            const Shares desired = final ? 0 : (static_cast<Shares>(size) / lot[j]) * lot[j];
            orders[j] = desired - held[j];
            changes += std::abs(orders[j]) * prev;
            // This archive prints at most seven decimals. Compute cents
            // using integer arithmetic, independent of Python Decimal.
            if (!std::isfinite(prev) || prev <= 0. || prev > 1.e7) return -5;
            const Shares ticks = std::llround(prev * 10000000.);
            if (std::abs(prev * 10000000. - ticks) > 1.e-4) return -6;
            ceiling[j] = ((ticks * 103) / 10000000) / 100.;
            if (orders[j] > 0) reserve += orders[j] * ceiling[j];
        }
        if (!final && changes < band * equity) std::fill(orders.begin(), orders.end(), 0);
        const double scale = reserve > 0. ? std::min(1., available / (reserve * (1. + fee))) : 1.;
        int submissions = 0, executions = 0;
        const double buying_power = available;
        double volume = 0., gross = 0., reserved = 0.;
        for (int j = 0; j < width; ++j) {
            const int k = i * width + j;
            Shares qty = orders[j];
            if (qty > 0) qty = static_cast<Shares>((qty / lot[j]) * scale) * lot[j];
            if (qty > 0) reserved += qty * ceiling[j];
            sent[k] = qty / lot[j];
            submissions += qty != 0;
            if (qty > 0 && mark[j] >= ceiling[j]) qty = 0;
            filled[k] = qty / lot[j];
            executions += qty != 0;
            const double value = qty * mark[j];
            if (qty > 0) available -= value * (1. + fee);
            if (qty < 0) release[i + wait[i]] -= value * (1. - fee);
            held[j] += qty;
            if (held[j] < 0 || (final && held[j] != 0)) return -3;
            volume += std::abs(value);
            gross += held[j] * mark[j];
        }
        if (reserved * (1. + fee) > buying_power + 1.e-7) return -8;
        pnl -= fee * volume;
        const double next = equity + pnl;
        if (!std::isfinite(next) || available < -1.e-7 || next < gross - 1.e-6 || next <= 0.)
            return -4;
        double* row = results + 7 * i;
        row[0] = pnl / equity;
        row[1] = volume / equity;
        row[2] = fee * volume;
        row[3] = available;
        row[4] = gross / next;
        row[5] = submissions;
        row[6] = executions;
        equity = next;
    }
    return 0;
}
