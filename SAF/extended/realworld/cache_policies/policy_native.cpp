// Adapter for libCacheSim's native get and non-mutating find entry points.
#include <libCacheSim/evictionAlgo.h>
#include <algorithm>
#include <charconv>
#include <cctype>
#include <cstdio>
#include <iostream>
#include <limits>
#include <set>
#include <stdexcept>
#include <string>
#include <unistd.h>
#include <vector>

extern "C" void write_policy_audit(void);

static std::vector<uint64_t> read_array(const std::string &line) {
    const char *p = line.data();
    const char *end = p + line.size();
    auto space = [&]() { while (p != end && std::isspace(static_cast<unsigned char>(*p))) ++p; };
    auto take = [&](char c) {
        space();
        if (p == end || *p != c) return false;
        ++p;
        return true;
    };
    std::vector<uint64_t> result;
    if (!take('[')) throw std::runtime_error("expected JSON array");
    if (!take(']')) {
        do {
            uint64_t page;
            space();
            auto parsed = std::from_chars(p, end, page);
            if (parsed.ec != std::errc{} || parsed.ptr == p)
                throw std::runtime_error("invalid unsigned page ID");
            p = parsed.ptr;
            result.push_back(page);
        } while (take(','));
        if (!take(']')) throw std::runtime_error("unterminated JSON array");
    }
    space();
    if (p != end) throw std::runtime_error("unexpected trailing characters");
    return result;
}

int main(int argc, char **argv) {
    if (argc < 3 || argc > 4) {
        std::cerr << "usage: policy_native POLICY CAPACITY_PAGES [--counts]\n";
        return 2;
    }
    try {
        const std::string policy = argv[1];
        const auto cap = std::stoll(argv[2]);
        const bool counts = argc == 4 && std::string(argv[3]) == "--counts";
        constexpr int page_size = 4096;
        if (cap < 1 || cap > std::numeric_limits<int64_t>::max() / page_size ||
            (argc == 4 && !counts)) throw std::runtime_error("invalid options");
        FILE *response = fdopen(dup(STDOUT_FILENO), "w");
        if (!response || dup2(STDERR_FILENO, STDOUT_FILENO) == -1)
            throw std::runtime_error("could not separate protocol from upstream logging");
        auto params = default_common_cache_params();
        params.cache_size = cap * page_size;
        params.hashpower = 14;
        params.consider_obj_metadata = false;
        cache_t *cache = nullptr;
        if (policy == "SIEVE") cache = Sieve_init(params, nullptr);
        else if (policy == "3L") cache = ThreeLCache_init(params, "objective=object-miss-ratio");
        else if (policy == "S4FIFO") cache = S4FIFO_init(params, nullptr);
        else if (policy == "FIFO") cache = FIFO_init(params, nullptr);
        else if (policy == "LRU") cache = LRU_init(params, nullptr);
        else if (policy == "CLOCK") cache = Clock_init(params, nullptr);
        else if (policy == "LFU") cache = LFU_init(params, nullptr);
        else if (policy == "ARC") cache = ARC_init(params, nullptr);
        else throw std::runtime_error("unknown policy " + policy);
        if (!cache) throw std::runtime_error("native cache initialization failed");
        auto *request = new_request();
        request->obj_size = page_size;
        std::set<uint64_t> residents;
        std::string line;
        while (std::getline(std::cin, line)) {
            const auto pages = read_array(line);
            size_t misses = 0;
            for (auto page : pages) {
                request->obj_id = page;
                ++request->clock_time;
                if (!cache->get(cache, request)) ++misses;
            }
            if (counts) {
                std::fprintf(response, "%zu\n", misses);
            } else {
                residents.insert(pages.begin(), pages.end());
                for (auto it = residents.begin(); it != residents.end();) {
                    request->obj_id = *it;
                    if (!cache->find(cache, request, false)) it = residents.erase(it);
                    else ++it;
                }
                if (static_cast<int64_t>(residents.size()) != cache->get_n_obj(cache) ||
                    static_cast<int64_t>(residents.size()) > cap)
                    throw std::runtime_error("native cache residency invariant failed");
                std::fputc('[', response);
                for (auto it = residents.begin(); it != residents.end(); ++it)
                    std::fprintf(response, "%s%llu", it == residents.begin() ? "" : ",",
                                 static_cast<unsigned long long>(*it));
                std::fputs("]\n", response);
            }
            std::fflush(response);
        }
        cache->cache_free(cache);
        free_request(request);
        std::fclose(response);
        write_policy_audit();
    } catch (const std::exception &e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
