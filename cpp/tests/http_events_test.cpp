#include "xgc2/xrpc/http.hpp"
#include <cassert>
#include <cstring>
#include <map>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <thread>
#include <unistd.h>

using namespace xgc2::xrpc;
using namespace std::chrono_literals;
namespace {
struct Peer {
  int fd = ::socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
  explicit Peer(const std::string &path) {
    assert(fd >= 0);
    timeval timeout{3, 0};
    assert(::setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout,
                        sizeof(timeout)) == 0);
    sockaddr_un address{};
    address.sun_family = AF_UNIX;
    assert(path.size() < sizeof(address.sun_path));
    std::memcpy(address.sun_path, path.c_str(), path.size() + 1);
    assert(::connect(fd, reinterpret_cast<sockaddr *>(&address),
                     sizeof(address)) == 0);
  }
  ~Peer() { ::close(fd); }
  void send(std::string request) {
    assert(::send(fd, request.data(), request.size(), MSG_NOSIGNAL) ==
           static_cast<ssize_t>(request.size()));
  }
  std::string bytes(std::size_t n) {
    std::string s(n, '\0');
    for (std::size_t at = 0; at < n;) {
      const auto got = ::recv(fd, &s[at], n - at, 0);
      assert(got > 0);
      at += static_cast<std::size_t>(got);
    }
    return s;
  }
  std::string line() {
    std::string s;
    while (s.size() < 16384) {
      auto c = bytes(1);
      if (c == "\r") {
        assert(bytes(1) == "\n");
        return s;
      }
      s += c;
    }
    assert(false);
    return {};
  }
  int headers(std::map<std::string, std::string> *fields = nullptr) {
    auto status = line();
    assert(status.size() > 11);
    for (auto field = line(); !field.empty(); field = line()) {
      auto split = field.find(": ");
      assert(split != field.npos);
      if (fields)
        (*fields)[field.substr(0, split)] = field.substr(split + 2);
    }
    return std::stoi(status.substr(9, 3));
  }
  std::string chunk() {
    auto length = std::stoul(line(), nullptr, 16);
    auto data = bytes(length);
    assert(line().empty());
    return data;
  }
};
template <class T> void await(T check) {
  auto until = Clock::now() + 3s;
  while (!check() && Clock::now() < until)
    std::this_thread::sleep_for(2ms);
  assert(check());
}
} // namespace

int main() {
  const auto dir = "/tmp/xrpc-events-" + new_instance_id();
  assert(::mkdir(dir.c_str(), 0700) == 0);
  const auto path = dir + "/s";
  HttpLimits limits;
  limits.request_timeout = 30ms;
  std::atomic<int> changes{1}, reads{0};
  bool drain = false;
  std::atomic<bool> finish{false};
  auto small =
      std::make_shared<HttpEventFrame>("rev:1", "sample", "x\r\ny\rz\n");
  const std::string first =
      "id: rev:1\nevent: sample\ndata: x\ndata: y\ndata: z\ndata: \n\n";
  assert(small->bytes() == first);
  auto next = std::make_shared<HttpEventFrame>("rev:2", "sample", "second");
  auto big = std::make_shared<HttpEventFrame>("rev:3", "sample",
                                              std::string(900000, 'b'));
  try {
    HttpEventFrame bad("bad\n", "x", "ok");
    assert(false);
  } catch (const std::invalid_argument &) {
  }
  try {
    HttpEventFrame bad("ok", "closing", "ok");
    assert(false);
  } catch (const std::invalid_argument &) {
  }
  try {
    HttpEventFrame bad("ok", "x", "\n\n\n", 10);
    assert(false);
  } catch (const std::length_error &) {
  }
  HttpServer server(
      {path},
      [&](HttpRequest req, HttpReply reply) {
        const auto resource = req.target.substr(0, req.target.find('?'));
        if (resource == "/finite") {
          HttpResponse r;
          r.body = "ok";
          reply.complete(std::move(r));
          return;
        }
        reply.serve_events(
            req,
            [&, resource](const std::string &cursor, bool initial) {
              ++reads;
              if (resource == "/once")
                return initial
                           ? HttpEventRead{HttpEventState::send, small, true}
                           : HttpEventRead{HttpEventState::finished, {}};
              if (resource == "/large")
                return HttpEventRead{HttpEventState::send, big};
              if (cursor == "stale")
                return HttpEventRead{HttpEventState::cursor_gone, {}};
              const auto &event = changes.load() == 1 ? small : next;
              return cursor == event->id()
                         ? HttpEventRead{}
                         : HttpEventRead{HttpEventState::send, event};
            },
            {70ms, 200ms});
      },
      limits, {"incarnation", {}});
  server.set_read_only_resources({"/events", "/once", "/large", "/finite"});
  std::thread owner([&] {
    while (!finish.load())
      server.poll_one_for(1s);
    drain = server.drain_until(Clock::now() + 2s);
  });
  auto query = [&](std::string req) {
    Peer p(path);
    p.send(req);
    return p.headers();
  };
  for (int i = 0; i < 1000; ++i)
    server.wake_events();
  assert(reads == 0 && server.event_subscribers() == 0);
  assert(query("GET /missing HTTP/1.1\r\nHost: private\r\n\r\n") == 404);
  assert(query("POST /finite HTTP/1.1\r\nHost: private\r\n\r\n") == 405);
  assert(query("HEAD /events HTTP/1.1\r\nHost: private\r\n\r\n") == 405);
  assert(query("GET /events HTTP/1.1\r\nHost: private\r\nAccept: "
               "text/plain\r\n\r\n") == 406);
  assert(query("GET /events HTTP/1.1\r\nLast-Event-ID: a\r\nLast-Event-ID: "
               "b\r\n\r\n") == 400);
  assert(query("GET /events?after=%00 HTTP/1.1\r\nHost: unix\r\n\r\n") == 400);
  assert(query("GET /finite HTTP/1.1\r\nX-Xrpc-Instance-ID: old\r\n\r\n") ==
         409);
  assert(query("GET /finite HTTP/1.1\r\nX-Request-ID: \r\n\r\n") == 400);
  {
    Peer p(path);
    p.send("GET /finite HTTP/1.0\r\n\r\n");
    assert(::shutdown(p.fd, SHUT_WR) == 0);
    assert(p.headers() == 200);
    assert(p.bytes(2) == "ok");
  }
  {
    Peer p(path);
    p.send("GET /once HTTP/1.1\r\nHost: unix\r\nAccept: text/*\r\n\r\n");
    assert(p.headers() == 200);
    assert(p.chunk() == first);
    assert(p.chunk().empty());
    p.send("GET /finite HTTP/1.1\r\nHost: unix\r\n\r\n");
    assert(p.headers() == 200);
    assert(p.bytes(2) == "ok");
  }
  { // A large stalled peer uses one bounded write and leaves other clients
    // responsive.
    const int before = reads.load();
    Peer slow(path);
    int buffer = 4096;
    assert(::setsockopt(slow.fd, SOL_SOCKET, SO_RCVBUF, &buffer,
                        sizeof(buffer)) == 0);
    slow.send("GET /large HTTP/1.1\r\nAccept: text/event-stream\r\n\r\n");
    assert(slow.headers() == 200);
    assert(server.event_subscribers() == 1);
    for (int i = 0; i < 20000; ++i)
      server.wake_events();
    assert(query("GET /finite HTTP/1.1\r\nHost: unix\r\n\r\n") == 200);
    await([&] { return server.event_subscribers() == 0; });
    assert(reads.load() == before + 1);
  }
  {
    Peer p(path);
    p.send("GET /events?after=rev%3A1 HTTP/1.1\r\nLast-Event-ID: "
           "stale\r\nX-Request-ID: test\r\nX-Xrpc-Instance-ID: "
           "incarnation\r\n\r\n");
    std::map<std::string, std::string> h;
    assert(p.headers(&h) == 200 && h["Cache-Control"] == "no-cache" &&
           h["Content-Type"] == "text/event-stream");
    assert(h["X-Xrpc-Instance-ID"] == "incarnation" &&
           h["X-Request-ID"] == "test");
    assert(p.chunk() == "id:\nevent: reset\ndata: {}\n\n" &&
           p.chunk() == first);
    assert(p.chunk() == ": hb\n\n"); // longer than the unary budget
    changes = 2;
    server.wake_events();
    assert(p.chunk() == next->bytes());
  }
  await([&] { return server.event_subscribers() == 0; });
  {
    Peer p(path);
    p.send("GET /events?after=rev%3A2 HTTP/1.1\r\nHost: unix\r\n\r\n");
    assert(p.headers() == 200);
    assert(p.chunk() == ": hb\n\n"); // encoded query recognized, no replay
    finish = true;
    server.wake();
    assert(p.chunk() == "event: closing\ndata: {}\n\n");
    assert(p.chunk().empty());
  }
  owner.join();
  assert(drain && server.event_subscribers() == 0 &&
         server.stats().inflight_calls == 0);
  ::unlink((path + ".xrpc.lock").c_str());
  assert(::rmdir(dir.c_str()) == 0);
  // Only the explicit legacy resource policy permits a 0600 endpoint in /tmp.
  const auto sticky = "/tmp/xrpc-edge-" + new_instance_id() + ".sock";
  try {
    UnixPathLease reject({sticky});
    assert(false);
  } catch (const std::runtime_error &) {
  }
  {
    UnixPathLease lease({sticky}, UnixParentPolicy::private_or_root_sticky);
    const int fd = lease.bind_stream(2);
    struct stat st {};
    assert(::lstat(sticky.c_str(), &st) == 0);
    assert(S_ISSOCK(st.st_mode) && (st.st_mode & 0777) == 0600);
    ::close(fd);
  }
  assert(::access(sticky.c_str(), F_OK) != 0);
  ::unlink((sticky + ".xrpc.lock").c_str());
}
