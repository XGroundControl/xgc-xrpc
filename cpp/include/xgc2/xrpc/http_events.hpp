#pragma once
#include <chrono>
#include <cstddef>
#include <functional>
#include <memory>
#include <string>
#include <string_view>

namespace xgc2 {
namespace xrpc {
// Immutable SSE frame. A snapshot publisher can share one encoding across its
// subscribers. Construction rejects invalid metadata or an oversized frame.
class HttpEventFrame {
public:
  HttpEventFrame(std::string id, std::string_view type, std::string_view data,
                 std::size_t max_bytes = 1048576);
  const std::string &id() const noexcept { return id_; }
  const std::string &bytes() const noexcept { return bytes_; }

private:
  std::string id_, bytes_;
};

enum class HttpEventState { idle, send, cursor_gone, finished };
struct HttpEventRead {
  HttpEventState state = HttpEventState::idle;
  std::shared_ptr<const HttpEventFrame> frame;
  // Read another already-ready journal entry after this write completes.
  // A latest-snapshot source leaves this false and calls wake_events on change.
  bool more = false;
};
// Called only on the HTTP owner thread. The cursor names the last completed
// frame. initial is true on subscription and on a fresh read after reset.
// Return promptly. Captures are released when this subscriber leaves.
using HttpEventSource =
    std::function<HttpEventRead(const std::string &after, bool initial)>;
struct HttpEventOptions {
  std::chrono::milliseconds heartbeat{15000};
  std::chrono::milliseconds write_timeout{10000};
};
} // namespace xrpc
} // namespace xgc2
