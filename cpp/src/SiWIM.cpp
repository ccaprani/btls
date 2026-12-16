#include "VehicleTrafficFile.h"
#include "CSVParse.h"
#include "ConfigData.h"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <unordered_map>

// Detailed SiWIM exports identify fields by name. An empty field in the
// unused axle columns is normal, but a missing measurement is not zero.
void CVehicleTrafficFile::ReadSiwim(const std::filesystem::path& file, bool garage)
{
    CCSVParse csv;
    if (!std::filesystem::is_regular_file(file) || !csv.OpenFile(file.string(), ","))
        throw std::runtime_error("Cannot open SiWIM file: " + file.string());

    std::string line;
    csv.getline(line);
    if (line.empty()) throw std::invalid_argument("SiWIM file has no header");
    std::unordered_map<std::string, size_t> columns;
    for (size_t i = 0; i < csv.getnfield(); ++i)
    {
        auto name = csv.getfield(i);
        if (i == 0 && name.compare(0, 3, "\xEF\xBB\xBF") == 0)
            name.erase(0, 3);
        if (!name.empty() && !columns.emplace(name, i).second)
            throw std::invalid_argument("Duplicate SiWIM column: " + name);
    }

    const auto& calendar = CConfigData::get().Time;
    size_t row = 1;
    auto invalid = [&](const std::string& name) {
        return std::invalid_argument("SiWIM row " + std::to_string(row) + ": missing or invalid " + name);
    };
    auto field = [&](const std::string& name) {
        const auto it = columns.find(name);
        return it == columns.end() ? std::string() : csv.getfield(it->second);
    };
    auto number = [&](const std::string& name) {
        std::string text = field(name);
        std::replace(text.begin(), text.end(), ',', '.');
        std::istringstream input(text);
        double value;
        if (!(input >> value) || !(input >> std::ws).eof() || !std::isfinite(value) || value < 0)
            throw invalid(name);
        return value;
    };

    // getline returns false on the final unterminated record as well as at EOF.
    bool more = true;
    while (more)
    {
        more = csv.getline(line) != 0;
        ++row;
        if (line.empty()) continue;

        auto vehicle = std::make_shared<CVehicle>();
        vehicle->setHead(static_cast<int>(m_vVehicles.size() + 1));
        const auto stamp = field("wim.ts");
        if (stamp.size() != 23) throw invalid("wim.ts");
        for (size_t i = 0; i < stamp.size(); ++i)
        {
            const bool separator = i == 4 || i == 7 || i == 10 || i == 13 || i == 16 || i == 19;
            if (separator ? stamp[i] != '-' : (stamp[i] < '0' || stamp[i] > '9'))
                throw invalid("wim.ts");
        }
        const int year = std::stoi(stamp.substr(0, 4));
        const int month = std::stoi(stamp.substr(5, 2));
        const int day = std::stoi(stamp.substr(8, 2));
        const int hour = std::stoi(stamp.substr(11, 2));
        const int minute = std::stoi(stamp.substr(14, 2));
        const double seconds = std::stoi(stamp.substr(17, 2)) + std::stoi(stamp.substr(20, 3)) / 1000.0;
        const bool leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
        const int days[] = {0, 31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
        if (year == 0 || month < 1 || month > 12 || day < 1 || day > days[month] ||
            hour >= 24 || minute >= 60 || seconds >= 60)
            throw invalid("wim.ts");
        if (!garage && (year < 2010 || day > calendar.DAYS_PER_MT || month > calendar.MTS_PER_YR))
            throw invalid("wim.ts (outside the BTLS calendar)");
        vehicle->setRecordedDateTime(year, month, day, hour, minute, seconds);
        if (!garage && !m_vVehicles.empty() && vehicle->getTime() < m_vVehicles.back()->getTime())
            throw invalid("wim.ts (out of order)");

        const double speed = number("wim.v");
        if (speed == 0) throw invalid("wim.v");
        vehicle->setVelocity(speed);
        const double lane = number("wim.lane");
        if (lane < 1 || lane > 65535 || std::floor(lane) != lane) throw invalid("wim.lane");
        vehicle->setLocalLane(static_cast<size_t>(lane));
        vehicle->setDirection(1);
        vehicle->setTrans(1.8);  // Same nominal transverse position as a PyBTLS vehicle.
        vehicle->setGVW(number("wim.gvw"));
        vehicle->setLength(number("wim.whlbse"));

        const double count = number("wim.naxles");
        if (count < 1 || count > columns.size() || std::floor(count) != count)
            throw invalid("wim.naxles");
        const auto axles = static_cast<size_t>(count);
        vehicle->setNoAxles(axles);
        size_t groups = 1;
        for (size_t i = 0; i < axles; ++i)
        {
            vehicle->setAW(i, number("wim.acws.w." + std::to_string(i)));
            if (i + 1 < axles)
            {
                const double spacing = number("wim.ads.d." + std::to_string(i));
                vehicle->setAS(i, spacing);
                if (spacing == 0) throw invalid("wim.ads.d." + std::to_string(i));
                if (spacing >= 2.1) ++groups;  // Same grouping as CVehClassPattern.
            }
        }
        const auto pattern = field("wim.axgrps");
        if (!pattern.empty() && pattern.find_first_not_of("0123456789") == std::string::npos)
            groups = pattern.size();
        vehicle->setNoAxleGroups(groups);
        m_pVehClassification->setClassification(vehicle);
        m_vVehicles.push_back(vehicle);
    }
    if (m_vVehicles.empty())
        throw std::invalid_argument("SiWIM file has no vehicle records");
}
