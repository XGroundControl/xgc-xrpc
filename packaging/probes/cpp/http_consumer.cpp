#include <xgc2/xrpc/http.hpp>
#include <xgc2/xrpc/method_http.hpp>

int main() {
  const auto body = xgc2::xrpc::describe_json("diagnostics", "1", "test", true);
  const xgc2::xrpc::HttpEventFrame frame("1", "snapshot", body);
  return frame.bytes() == "id: 1\nevent: snapshot\ndata: " + body + "\n\n" ? 0 : 1;
}
