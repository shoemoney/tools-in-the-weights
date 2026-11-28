package netutil

import (
	"encoding/xml"
	"io"
	"strings"
)

// DecodeXML decodes an RSS-style document that Fetch has already converted to
// UTF-8, so any encoding named in the XML declaration is ignored.
func DecodeXML(body string, v any) error {
	d := xml.NewDecoder(strings.NewReader(body))
	d.Strict = false
	d.CharsetReader = func(_ string, in io.Reader) (io.Reader, error) { return in, nil }
	return d.Decode(v)
}
