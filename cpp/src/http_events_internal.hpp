#pragma once
#include "xgc2/xrpc/http.hpp"

namespace xgc2 {
namespace xrpc {
namespace detail {
// An empty response body indicates a valid handshake.
HttpResponse event_handshake(const HttpRequest &request, std::string &cursor);
} // namespace detail
} // namespace xrpc
} // namespace xgc2
