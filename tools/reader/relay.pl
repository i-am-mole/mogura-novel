# Two ends of the same tunnel. Only the outside process can connect to the Internet.
use strict;
use warnings;
use IO::Socket::UNIX;
use IO::Socket::INET;
use IO::Select;

sub forward {
    my ($a, $b) = @_;
    my $sel = IO::Select->new($a, $b);
    while (my @ready = $sel->can_read(180)) {
        for my $from (@ready) {
            sysread($from, my $data, 16384) or return;
            my $to = fileno($from) == fileno($a) ? $b : $a;
            while (length $data) {
                my $n = syswrite($to, $data) or return;
                substr($data, 0, $n, "");
            }
        }
    }
}

my $outside = shift eq "outside";
my $server = $outside
    ? IO::Socket::UNIX->new(Local => "gateway.sock", Listen => 8)
    : IO::Socket::INET->new(LocalAddr => "127.0.0.1", LocalPort => 31742, Listen => 8);
die "reader listener failed" unless $server;
$SIG{CHLD} = "IGNORE";
while (my $client = $server->accept) {
    my $child = fork;
    die "fork" unless defined $child;
    if ($child) { close $client; next; }
    close $server;
    alarm 300;
    if ($outside) {
        my $first = <$client> // "";
        while (<$client>) { last if /^\r?$/; }
        if ($first !~ m{^CONNECT chatgpt\.com:443 HTTP/1\.[01]\r?\n\z}) {
            print $client "HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n";
            exit;
        }
        my $up = IO::Socket::INET->new(PeerHost => "chatgpt.com", PeerPort => 443, Timeout => 12)
            or die "upstream unavailable";
        print $client "HTTP/1.1 200 OK\r\n\r\n";
        forward($client, $up);
    } else {
        my $up = IO::Socket::UNIX->new(Peer => "/gw") or die "relay unavailable";
        forward($client, $up);
    }
    exit;
}
