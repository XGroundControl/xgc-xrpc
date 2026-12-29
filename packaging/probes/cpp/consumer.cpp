#include <xgc/xrpc/json_http.hpp>
#include <xgc/xrpc/bootstrap.hpp>
#include <xgc/xrpc/diagnostics.hpp>
#include <xgc/xrpc/method_http.hpp>
#include <condition_variable>
#include <mutex>
#ifdef XRPC_CHECK_GRPC
#include <xgc/xrpc/grpc.hpp>
#endif
int main() {
  using xgc::xrpc::HttpEventFrame;
  const HttpEventFrame event("1", "snapshot", "{}");
  if (event.bytes() != "id: 1\nevent: snapshot\ndata: {}\n\n")
    return 11;
  xgc::xrpc::Json value;
  if (!xgc::xrpc::parse_json("{\"n\":18446744073709551615}", value) ||
      value["n"].get<std::uint64_t>() != UINT64_MAX) return 9;
  if (xgc::xrpc::json_response(value, 128).status != 200) return 10;
  try {
    (void)xgc::xrpc::parseBootstrapBinding("{}");
    return 7;
  } catch (const xgc::xrpc::BootstrapError &error) {
    if (error.code != xgc::xrpc::BootstrapErrorCode::InvalidInput) return 8;
  }
  // The method router (method.hpp comes with the udp component, its http adapter with
  // this one): a call under /v1/call/ reaches its handler, any other target is left alone.
  xgc::xrpc::MethodRouter router;
  bool echoed = false;
  router.add("probe.v1/Echo", [&echoed](xgc::xrpc::MethodRequest request, xgc::xrpc::MethodReply reply) {
    echoed = request.body == "{}";
    reply.complete(request.body);
  });
  xgc::xrpc::HttpRequest routed;
  routed.method = "POST";
  routed.target = "/v1/call/probe.v1/Echo";
  routed.body = "{}";
  routed.headers.emplace_back("Content-Type", "application/json");
  if (!xgc::xrpc::handle_method_call(router, routed, xgc::xrpc::HttpReply{}) || !echoed) return 11;
  routed.target = "/v1/describe";
  if (xgc::xrpc::handle_method_call(router, routed, xgc::xrpc::HttpReply{})) return 12;
  const xgc::xrpc::HttpLimits limits;
  const auto instance = xgc::xrpc::new_instance_id();
  xgc::xrpc::HttpClient client("/unused-installed-sdk-probe.sock", limits, instance);
  client.close();
  if (xgc::xrpc::diagnostic_code_name(xgc::xrpc::DiagnosticCode::CallCompleted).empty()) return 6;
  xgc::xrpc::StopSource stop;
  stop.request_stop();
  std::mutex mutex;
  std::unique_lock<std::mutex> lock(mutex);
  std::condition_variable condition;
  if (xgc::xrpc::wait_until(condition, lock, stop.get_token(),
                             std::chrono::steady_clock::now() + std::chrono::seconds(10),
                             [] { return false; })) return 2;
  if (!stop.get_token().stop_requested() || limits.connections == 0) return 3;
#ifdef XRPC_CHECK_GRPC
  const xgc::xrpc::GrpcLimits grpc_limits;
  if (grpc_limits.inflight == 0) return 4;
  xgc::xrpc::GrpcAdmission admission(instance, grpc_limits);
  admission.request_stop();
  if (!admission.wait_until(xgc::xrpc::GrpcClock::now())) return 5;
#endif
  return 0;
}
