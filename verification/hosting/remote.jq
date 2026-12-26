# The owner pins the reviewed live deployment and rotates it after a successful release.
($expected | test("^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")) and
(.settings | .success == true and .result.bindings == []) and
(.subdomain | .success == true and .result.enabled == false and .result.previews_enabled == false) and
(.domains | .success == true and
  (.result_info.total_count == null or .result_info.total_count == 1) and
  (.result_info.total_pages == null or .result_info.total_pages == 1) and
  (.result | type == "array" and length == 1 and
    (.[0] | .service == "zudo-kohaku" and .hostname == "kohaku.zudolab.dev" and
      .environment == "production" and .enabled == true and .previews_enabled == false))) and
(.deployments | .success == true and
  (.result.deployments[0] | .id == $expected and
    (.versions | type == "array" and length == 1 and .[0].percentage == 100)))
