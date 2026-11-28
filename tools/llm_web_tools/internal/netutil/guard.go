package netutil

import (
	"fmt"
	"net"
	"net/netip"
	"net/url"
	"os"
	"strconv"
	"strings"
	"syscall"
)

// AllowPrivateEnv names the environment variable that switches the private
// address guard off. It is deliberately not a flag: a web page can talk a model
// into adding a flag, but it cannot set the user's environment.
const AllowPrivateEnv = "LLM_WEB_TOOLS_ALLOW_PRIVATE"

// AllowPrivate reports whether the user has disabled the address guard.
func AllowPrivate() bool { return os.Getenv(AllowPrivateEnv) == "1" }

// guardExempt lets in-package tests let one loopback address through the
// guard while keeping the rest of the checks active. It is nil in production.
var guardExempt func(netip.AddrPort) bool

var blockedPrefixes = mustPrefixes(
	"0.0.0.0/8",       // "this network"
	"100.64.0.0/10",   // carrier-grade NAT, also used by tailnets
	"192.0.0.0/24",    // IETF protocol assignments
	"192.0.2.0/24",    // documentation
	"198.18.0.0/15",   // benchmarking
	"198.51.100.0/24", // documentation
	"203.0.113.0/24",  // documentation
	"240.0.0.0/4",     // reserved and broadcast
	"2001:db8::/32",   // documentation
	"2001::/32",       // Teredo
	"64:ff9b:1::/48",  // local-use NAT64
	"fec0::/10",       // deprecated site-local
	"::/96",           // deprecated IPv4-compatible
)

func mustPrefixes(list ...string) []netip.Prefix {
	out := make([]netip.Prefix, len(list))
	for i, s := range list {
		out[i] = netip.MustParsePrefix(s)
	}
	return out
}

var (
	nat64Prefix = netip.MustParsePrefix("64:ff9b::/96")
	sixToFour   = netip.MustParsePrefix("2002::/16")
)

// BlockedAddr returns a reason when ip must not be fetched by a model-driven
// tool, or "" when it is a public address.
func BlockedAddr(ip netip.Addr) string {
	ip = ip.WithZone("")
	if ip.Is4In6() {
		ip = ip.Unmap()
	}
	if ip.Is6() {
		b := ip.As16()
		switch {
		case nat64Prefix.Contains(ip):
			return BlockedAddr(netip.AddrFrom4([4]byte{b[12], b[13], b[14], b[15]}))
		case sixToFour.Contains(ip):
			return BlockedAddr(netip.AddrFrom4([4]byte{b[2], b[3], b[4], b[5]}))
		}
	}
	switch {
	case ip.IsUnspecified():
		return "unspecified address"
	case ip.IsLoopback():
		return "loopback address"
	case ip.IsPrivate():
		return "private address"
	case ip.IsLinkLocalUnicast(), ip.IsLinkLocalMulticast(), ip.IsInterfaceLocalMulticast():
		return "link-local address"
	case ip.IsMulticast():
		return "multicast address"
	}
	for _, p := range blockedPrefixes {
		if p.Contains(ip) {
			return "reserved address"
		}
	}
	return ""
}

// parseLegacyIPv4 recognises the inet_aton spellings that browsers and C
// resolvers accept (2130706433, 0x7f000001, 0177.0.0.1, 127.1) but that Go's
// parser does not. ok is true when host is spelled entirely with numbers.
func parseLegacyIPv4(host string) (ip netip.Addr, ok bool) {
	parts := strings.Split(host, ".")
	if len(parts) > 4 {
		return ip, false
	}
	vals := make([]uint64, len(parts))
	for i, p := range parts {
		if p == "" {
			return ip, false
		}
		base := 10
		s := p
		switch {
		case strings.HasPrefix(s, "0x") || strings.HasPrefix(s, "0X"):
			base, s = 16, s[2:]
			if s == "" {
				s = "0"
			}
		case len(s) > 1 && s[0] == '0':
			base, s = 8, s[1:]
		}
		v, err := strconv.ParseUint(s, base, 64)
		if err != nil {
			// Digits that are not valid in the chosen base still make this a
			// numeric spelling; anything else is an ordinary hostname.
			if isAllDigits(p) {
				return ip, true
			}
			return ip, false
		}
		vals[i] = v
	}
	return netip.Addr{}, true
}

func isAllDigits(s string) bool {
	for _, r := range s {
		if r < '0' || r > '9' {
			return false
		}
	}
	return s != ""
}

// ValidateURL checks a URL before any connection is made. It rejects other
// schemes, embedded credentials, and hosts that are literally a private
// address or a non-standard numeric spelling of one. Names are resolved and
// checked again at connect time, so this is the early, friendly half.
func ValidateURL(raw string, allowPrivate bool) (*url.URL, error) {
	u, err := url.Parse(raw)
	if err != nil {
		return nil, fmt.Errorf("invalid URL %q", raw)
	}
	if u.Scheme != "http" && u.Scheme != "https" {
		if u.Scheme == "" {
			return nil, fmt.Errorf("URL %q has no scheme; it must start with http:// or https://", raw)
		}
		return nil, fmt.Errorf("URL scheme %q is not allowed; only http and https", u.Scheme)
	}
	if u.User != nil {
		return nil, fmt.Errorf("URLs with credentials (user:password@) are not allowed")
	}
	host := u.Hostname()
	if host == "" {
		return nil, fmt.Errorf("URL %q has no host", raw)
	}
	if allowPrivate || AllowPrivate() {
		return u, nil
	}
	h := strings.TrimSuffix(strings.ToLower(host), ".")
	if h == "localhost" || strings.HasSuffix(h, ".localhost") {
		return nil, blockedErr(host, "loopback address")
	}
	if ip, err := netip.ParseAddr(h); err == nil {
		port, _ := strconv.Atoi(u.Port())
		if guardExempt != nil && guardExempt(netip.AddrPortFrom(ip.Unmap(), uint16(port))) {
			return u, nil
		}
		if why := BlockedAddr(ip); why != "" {
			return nil, blockedErr(host, why)
		}
		return u, nil
	}
	if _, numeric := parseLegacyIPv4(h); numeric {
		return nil, &BlockedError{Msg: fmt.Sprintf("host %q is a non-standard numeric address; write IPv4 addresses as four dotted numbers", host)}
	}
	return u, nil
}

// BlockedError is returned when the address guard refuses a target.
type BlockedError struct{ Msg string }

func (e *BlockedError) Error() string {
	return "blocked as a private address: " + e.Msg + "; this tool only fetches public web pages"
}

func blockedErr(host, why string) error {
	return &BlockedError{Msg: fmt.Sprintf("%s is not allowed (%s)", host, why)}
}

// controlFunc returns a net.Dialer Control hook. It runs after name
// resolution and just before connect, so it sees the exact address that will
// be dialled and a later DNS answer cannot swap the target.
func controlFunc(allowPrivate bool) func(network, address string, c syscall.RawConn) error {
	return func(network, address string, _ syscall.RawConn) error {
		if allowPrivate || AllowPrivate() {
			return nil
		}
		ap, err := netip.ParseAddrPort(address)
		if err != nil {
			host, _, serr := net.SplitHostPort(address)
			if serr != nil {
				return &BlockedError{Msg: fmt.Sprintf("unparseable address %q", address)}
			}
			a, perr := netip.ParseAddr(host)
			if perr != nil {
				return &BlockedError{Msg: fmt.Sprintf("unparseable address %q", address)}
			}
			ap = netip.AddrPortFrom(a, 0)
		}
		ip := ap.Addr().Unmap()
		if guardExempt != nil && guardExempt(netip.AddrPortFrom(ip, ap.Port())) {
			return nil
		}
		if why := BlockedAddr(ip); why != "" {
			return blockedErr(ip.String(), why)
		}
		return nil
	}
}
