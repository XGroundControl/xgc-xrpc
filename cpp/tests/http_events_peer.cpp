#include "xgc2/xrpc/http.hpp"
#include <iostream>
#include <thread>
using namespace xgc2::xrpc;

// Cross-language fixture. The first connection ends after "one"; a client
// must reconnect with that cursor to receive "two". EOF on stdin stops it.
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  const auto one =
      std::make_shared<HttpEventFrame>("one", "snapshot", "{\r\n\"n\":1}");
  const auto two =
      std::make_shared<HttpEventFrame>("two", "snapshot", "{\"n\":2}");
  HttpServer host({argv[1]}, [&](HttpRequest request, HttpReply reply) {
    reply.serve_events(
        request, [&, wrote = false](const std::string &after, bool) mutable {
          if (wrote)
            return HttpEventRead{HttpEventState::finished, {}};
          if (!after.empty() && after != "one")
            return HttpEventRead{HttpEventState::cursor_gone, {}};
          wrote = true;
          return HttpEventRead{HttpEventState::send, after.empty() ? one : two,
                               true};
        });
  });
  host.set_read_only_resources({"/events"});
  std::thread owner([&] { host.run(); });
  std::cout << "READY" << std::endl;
  std::cin.get();
  host.request_stop();
  owner.join();
}
