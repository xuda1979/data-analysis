// Physical shares, integer limit cents and a P&L ledger independent of NAV marks.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>

namespace {
constexpr int width = 5;
using Count = std::int64_t;
using Lots = std::array<Count, width>;
using Dollars = std::array<double, width>;
}  // namespace

extern "C" int physical(int days, const double* price, const double* w,
                        const double* income, const int* paid, const int* wait,
                        int split, double fee, double band, double capital,
                        int partial, int defer, double* daily, Count* sent,
                        Count* filled) {
    Lots held{};
    std::vector<double> sales(days + 5), dividends(days + 1);
    int deadline = -1;
    double nav = capital, cash = capital, accrued = 0.;
    for (int i = 0; i < days; ++i) {
        if (i == split) held[0] *= 2;
        cash += sales[i] + dividends[i];
        accrued -= dividends[i];
        const bool final = i + 1 == days;
        const bool active = i > 0 && !final;
        const bool release = i == deadline;
        if (release) deadline = -1;
        Dollars prev{}, limit{};
        Lots order{};
        std::array<bool, width> protect{};
        double gap = 0., eligible = 0.;
        for (int j = 0; j < width; ++j) {
            const int k = width * i + j;
            prev[j] = price[k] * (j == 0 && i < split ? 2. : 1.);
            if (!(prev[j] > 0. && prev[j] < 1.e7)) return -1;
            const Count ticks = std::llround(prev[j] * 10000000.);
            if (std::abs(ticks - prev[j] * 10000000.) > 1.e-4) return -2;
            limit[j] = ((103 * ticks) / 10000000) / 100.;
            const double desired = w[k] * nav / prev[j];
            if (!(desired >= 0. && desired < 1.e17)) return -3;
            order[j] = (final ? 0 : static_cast<Count>(desired)) - held[j];
            protect[j] = order[j] < 0 && (j < 2 || w[k] == 0.);
            const double amount = std::abs(order[j]) * prev[j];
            gap += amount;
            if (!protect[j]) eligible += amount;
        }
        if (!final && gap < band * nav) order.fill(0);
        if (active && partial && eligible > 0.) {
            const double fraction = std::max(0., 1. - .04 * nav / eligible);
            for (int j = 0; j < width; ++j)
                if (!protect[j]) order[j] = static_cast<Count>(order[j] * fraction);
        }

        double reserve = 0., optional_sales = 0., unfunded = 0.;
        for (int j = 0; j < width; ++j) {
            if (order[j] > 0) reserve += order[j] * limit[j];
            if (order[j] < 0 && !protect[j]) optional_sales -= order[j] * prev[j];
        }
        reserve *= 1. + fee;
        if (reserve > cash && reserve > 0.) {
            const double fraction = std::max(0., cash / reserve);
            for (int j = 0; j < width; ++j) {
                if (order[j] <= 0) continue;
                const Count funded = static_cast<Count>(order[j] * fraction);
                unfunded += (order[j] - funded) * prev[j];
                order[j] = funded;
            }
        }
        double pending = 0.;
        int first = -1;
        for (int d = i + 1; d <= i + 4; ++d) {
            if (sales[d] > 0. && first < 0) first = d;
            pending += sales[d];
        }
        if (active && defer && !release && first >= 0 && optional_sales > 0. && unfunded > 0.) {
            const double ratio = std::min({1., unfunded / optional_sales, pending / optional_sales});
            for (int j = 0; j < width; ++j) {
                if (order[j] >= 0 || protect[j]) continue;
                const Count withheld = static_cast<Count>(-order[j] * ratio);
                if (withheld && deadline < 0) deadline = first;
                order[j] += withheld;
            }
        }

        // Only now observe the close. Sum P&L on opening holdings and assess
        // fees on actual fills. Check the account balances separately.
        double pnl = 0., volume = 0., gross = 0., sold = 0., spent = 0., required = 0.;
        int submissions = 0, executions = 0;
        for (int j = 0; j < width; ++j) {
            const int k = i * width + j;
            const int units = j == 0 && i < split ? 2 : 1;
            const double close = price[k + width] * units;
            const double earned = held[j] * (income[k] * units);
            pnl += held[j] * (close - prev[j]) + earned;
            if (earned > 0.) {
                if (paid[k] <= i || paid[k] > days) return -4;
                dividends[paid[k]] += earned;
                accrued += earned;
            }
            sent[k] = order[j];
            submissions += order[j] != 0;
            if (order[j] > 0) required += order[j] * limit[j];
            const Count trade = order[j] > 0 && close >= limit[j] ? 0 : order[j];
            filled[k] = trade;
            executions += trade != 0;
            held[j] += trade;
            if (held[j] < 0 || (final && held[j] != 0)) return -5;
            gross += held[j] * close;
            volume += std::abs(trade) * close;
            if (trade > 0) spent += trade * close;
            if (trade < 0) sold -= trade * close;
        }
        if (required * (1. + fee) > cash + 1.e-7) return -6;
        cash -= spent * (1. + fee);
        const double net = sold * (1. - fee);
        sales[i + wait[i]] += net;
        pnl -= fee * volume;
        const double next = nav + pnl;
        const double balance = gross + cash + pending + net + accrued;
        if (!std::isfinite(next) || next <= 0. || next < gross - 1.e-7 ||
            cash < -1.e-7 || std::abs(balance - next) > 1.e-7 + 1.e-11 * next) return -7;
        double* row = daily + i * 7;
        row[0] = pnl / nav;
        row[1] = volume / nav;
        row[2] = fee * volume;
        row[3] = cash;
        row[4] = gross / next;
        row[5] = submissions;
        row[6] = executions;
        nav = next;
    }
    return 0;
}
