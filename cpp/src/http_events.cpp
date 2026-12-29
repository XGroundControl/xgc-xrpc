#include "http_events_internal.hpp"
#include <algorithm>
#include <boost/beast/core/string.hpp>

namespace xgc2 {
namespace xrpc {
namespace {
bool valid_cursor(std::string_view value) {
  return value.size() <= 1024 &&
         std::all_of(value.begin(), value.end(), [](unsigned char c) {
           return (c >= 32 || c == '\t') && c != 127;
         });
}
std::string_view trim(std::string_view s) {
  const auto begin = s.find_first_not_of(" \t");
  return begin == s.npos
             ? std::string_view{}
             : s.substr(begin, s.find_last_not_of(" \t") - begin + 1);
}
bool accepts(std::string_view value) {
  do {
    const auto comma = value.find(',');
    const auto media = trim(value.substr(0, comma));
    const auto type = trim(media.substr(0, media.find(';')));
    const boost::beast::string_view token(type.data(), type.size());
    if (boost::beast::iequals(token, "text/event-stream") ||
        boost::beast::iequals(token, "text/*") || type == "*/*")
      return true;
    if (comma == value.npos)
      break;
    value.remove_prefix(comma + 1);
  } while (!value.empty());
  return false;
}
int hex(char c) {
  if (c >= '0' && c <= '9')
    return c - '0';
  if (c >= 'a' && c <= 'f')
    return c - 'a' + 10;
  if (c >= 'A' && c <= 'F')
    return c - 'A' + 10;
  return -1;
}
bool unescape(std::string_view input, std::string &out) {
  out.clear();
  for (std::size_t i = 0; i < input.size(); ++i) {
    const char c = input[i];
    if (c != '%') {
      out += c == '+' ? ' ' : c;
      continue;
    }
    if (i + 2 >= input.size())
      return false;
    const int high = hex(input[i + 1]), low = hex(input[i + 2]);
    if (high < 0 || low < 0)
      return false;
    out += static_cast<char>(high * 16 + low);
    i += 2;
  }
  return true;
}
bool query_cursor(std::string_view target, std::string &cursor) {
  const auto q = target.find('?');
  if (q == target.npos)
    return true;
  target.remove_prefix(q + 1);
  std::string key;
  while (!target.empty()) {
    const auto amp = target.find('&');
    const auto part = target.substr(0, amp);
    const auto equal = part.find('=');
    if (unescape(part.substr(0, equal), key) && key == "after") {
      return equal == part.npos || unescape(part.substr(equal + 1), cursor);
    }
    if (amp == target.npos)
      break;
    target.remove_prefix(amp + 1);
  }
  return true;
}
} // namespace

HttpEventFrame::HttpEventFrame(std::string id, std::string_view type,
                               std::string_view data, std::size_t max_bytes)
    : id_(std::move(id)) {
  if (!valid_cursor(id_) || type.find_first_of("\r\n") != type.npos ||
      type == "reset" || type == "closing" || data.empty())
    throw std::invalid_argument("invalid HTTP event");
  auto append = [&](std::string_view text) {
    if (text.size() > max_bytes - bytes_.size())
      throw std::length_error("HTTP event exceeds frame limit");
    bytes_.append(text.data(), text.size());
  };
  if (!id_.empty()) {
    append("id: ");
    append(id_);
    append("\n");
  }
  if (!type.empty()) {
    append("event: ");
    append(type);
    append("\n");
  }
  for (;;) {
    const auto nl = data.find_first_of("\r\n");
    append("data: ");
    append(data.substr(0, nl));
    append("\n");
    if (nl == data.npos)
      break;
    const auto skip =
        data[nl] == '\r' && nl + 1 < data.size() && data[nl + 1] == '\n' ? 2
                                                                         : 1;
    data.remove_prefix(nl + skip);
  }
  append("\n");
}

HttpResponse detail::event_handshake(const HttpRequest &request,
                                     std::string &cursor) {
  if (request.method != "GET") {
    auto err = http_error(405, "invalid_argument",
                          "event streams are served with GET");
    err.headers.emplace_back("Allow", "GET");
    return err;
  }
  unsigned count = 0;
  bool has_accept = false, allowed = false;
  for (const auto &field : request.headers) {
    if (boost::beast::iequals(field.first, "Accept") && !field.second.empty()) {
      has_accept = true;
      allowed = allowed || accepts(field.second);
    } else if (boost::beast::iequals(field.first, "Last-Event-ID")) {
      if (++count > 1)
        return http_error(400, "invalid_argument",
                          "at most one Last-Event-ID is allowed");
      cursor = field.second;
    }
  }
  if (has_accept && !allowed)
    return http_error(406, "invalid_argument",
                      "this resource produces text/event-stream");
  if ((!count && !query_cursor(request.target, cursor)) ||
      !valid_cursor(cursor))
    return http_error(400, "invalid_argument", "invalid event cursor");
  return {};
}
} // namespace xrpc
} // namespace xgc2
