package netutil

import (
	"errors"
	"net/netip"
	"strings"
	"testing"
)

func TestValidateURLHostile(t *testing.T) {
	blocked := []string{
		"http://127.0.0.1/",
		"http://127.1/",
		"http://2130706433/",   // decimal
		"http://0x7f000001/",   // hex
		"http://0x7f.0.0.1/",   // dotted hex
		"http://0177.0.0.1/",   // octal
		"http://017700000001/", // octal, one number
		"http://0/",            // zero
		"http://0.0.0.0/",      // unspecified
		"http://localhost/",
		"http://LOCALHOST./",
		"http://app.localhost:8080/",
		"http://10.1.2.3/",
		"http://172.16.0.9/",
		"http://192.168.1.1/",
		"http://169.254.169.254/latest/meta-data/",
		"http://100.64.0.1/",
		"http://224.0.0.1/",
		"http://240.0.0.1/",
		"http://[::1]/",
		"http://[::]/",
		"http://[0:0:0:0:0:0:0:1]/",
		"http://[::ffff:127.0.0.1]/",
		"http://[::ffff:7f00:1]/",
		"http://[0:0:0:0:0:ffff:10.0.0.1]/",
		"http://[fe80::1]/",
		"http://[fd00::1]/",
		"http://[fc00::5]/",
		"http://[ff02::1]/",
		"http://[64:ff9b::7f00:1]/",
		"http://[2002:7f00:1::]/",
		"http://[64:ff9b:1::1]/",
		"http://[fec0::1]/",
		"http://[::7f00:1]/",
		"http://[2001:0:4136:e378:8000:63bf:3fff:fdd2]/",
	}
	for _, raw := range blocked {
		_, err := ValidateURL(raw, false)
		var be *BlockedError
		if !errors.As(err, &be) {
			t.Errorf("%s: want BlockedError, got %v", raw, err)
		}
	}
	rejected := []string{
		"ftp://example.com/file",
		"file:///etc/passwd",
		"gopher://example.com/",
		"javascript:alert(1)",
		"http://user:pass@example.com/",
		"http://user@example.com/",
		"example.com/page",
		"http:///nohost",
	}
	for _, raw := range rejected {
		if _, err := ValidateURL(raw, false); err == nil {
			t.Errorf("%s: should be rejected", raw)
		}
	}
	allowed := []string{
		"https://example.com/",
		"http://example.com:8080/a?b=c",
		"http://8.8.8.8/",
		"http://[2606:4700:4700::1111]/",
		"http://1e3.example/",
		"http://12345.example.com/",
	}
	for _, raw := range allowed {
		if _, err := ValidateURL(raw, false); err != nil {
			t.Errorf("%s: should be allowed, got %v", raw, err)
		}
	}
}

func TestAllowPrivateEnv(t *testing.T) {
	if _, err := ValidateURL("http://127.0.0.1/", false); err == nil {
		t.Fatal("loopback allowed without the env var")
	}
	t.Setenv(AllowPrivateEnv, "1")
	if _, err := ValidateURL("http://127.0.0.1/", false); err != nil {
		t.Errorf("env var did not open the guard: %v", err)
	}
	t.Setenv(AllowPrivateEnv, "yes")
	if _, err := ValidateURL("http://127.0.0.1/", false); err == nil {
		t.Error("only the value 1 should open the guard")
	}
}

func TestExplicitExemption(t *testing.T) {
	if _, err := ValidateURL("http://192.168.0.10:8888/", true); err != nil {
		t.Errorf("exempt request refused: %v", err)
	}
}

func TestControlChecksResolvedAddress(t *testing.T) {
	ctl := controlFunc(false)
	for _, addr := range []string{"127.0.0.1:80", "10.0.0.8:443", "[::1]:80", "[::ffff:192.168.0.1]:80", "169.254.169.254:80"} {
		if err := ctl("tcp", addr, nil); err == nil {
			t.Errorf("%s: dial should be refused", addr)
		}
	}
	for _, addr := range []string{"93.184.216.34:80", "[2606:4700:4700::1111]:443"} {
		if err := ctl("tcp", addr, nil); err != nil {
			t.Errorf("%s: dial refused: %v", addr, err)
		}
	}
	if err := controlFunc(true)("tcp", "127.0.0.1:80", nil); err != nil {
		t.Errorf("exempt client refused loopback: %v", err)
	}
}

func TestBlockedAddrReasons(t *testing.T) {
	cases := map[string]string{
		"127.0.0.1": "loopback", "10.0.0.1": "private", "169.254.1.1": "link-local",
		"239.1.1.1": "multicast", "0.0.0.0": "unspecified", "::ffff:10.0.0.1": "private",
	}
	for ip, want := range cases {
		got := BlockedAddr(netip.MustParseAddr(ip))
		if !strings.Contains(got, want) {
			t.Errorf("%s: reason %q, want it to contain %q", ip, got, want)
		}
	}
	if r := BlockedAddr(netip.MustParseAddr("1.1.1.1")); r != "" {
		t.Errorf("public address blocked: %s", r)
	}
}
