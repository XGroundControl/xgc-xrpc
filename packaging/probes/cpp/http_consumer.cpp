#include <xgc/xrpc/http.hpp>
#include <xgc/xrpc/method_http.hpp>

int main() {
  const auto body = xgc::xrpc::describe_json("diagnostics", "1", "test", true);
  const xgc::xrpc::HttpEventFrame frame("1", "snapshot", body);
  return frame.bytes() == "id: 1\nevent: snapshot\ndata: " + body + "\n\n" ? 0 : 1;
}
