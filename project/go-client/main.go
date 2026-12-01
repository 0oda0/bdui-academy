package main

import (
    "context"
    "encoding/json"
    "fmt"
    "io"
    "net/http"
    "time"
)

type Block struct {
    ID string `json:"id"`
    Type string `json:"type"`
    Text string `json:"text"`
    ActionScreen *string `json:"action_screen"`
}
type Config struct {
    SchemaVersion int `json:"schema_version"`
    Blocks []Block `json:"blocks"`
}
type Screen struct {
    Slug string `json:"slug"`
    Version int `json:"version"`
    Config Config `json:"config"`
}
func load(ctx context.Context, client *http.Client, url string) (Screen, error) {
    var screen Screen
    req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
    if err != nil { return screen, err }
    resp, err := client.Do(req)
    if err != nil { return screen, err }
    defer resp.Body.Close()
    if resp.StatusCode != http.StatusOK { return screen, fmt.Errorf("HTTP %d", resp.StatusCode) }
    err = json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(&screen)
    return screen, err
}
func main() {
    ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
    defer cancel()
    screen, err := load(ctx, &http.Client{Timeout: 4*time.Second}, "http://127.0.0.1:8000/render/home")
    if err != nil { fmt.Println("request failed:", err); return }
    fmt.Printf("screen=%s version=%d blocks=%d\n", screen.Slug, screen.Version, len(screen.Config.Blocks))
}
