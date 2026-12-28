# encoding: utf-8
# Imite la classe Event de Logstash pour exécuter nettoyer.rb sans démarrer Logstash.
class FauxEvent
  def initialize(h) = (@h, @m = h, {})
  def get(c) = c.start_with?("[@metadata]") ? @m[c[/\[(\w+)\]\z/, 1]] : @h[c]
  def set(c, v) = c.start_with?("[@metadata]") ? @m[c[/\[(\w+)\]\z/, 1]] = v : @h[c] = v
  def remove(c) = @h.delete(c)
  def to_hash = @h.dup
  def meta = @m
end

NETTOYEUR = Object.new
def NETTOYEUR.test(*) = nil
CHEMIN = File.expand_path("../Logstash/scripts/nettoyer.rb", __dir__)
NETTOYEUR.instance_eval(File.read(CHEMIN, encoding: "utf-8"), CHEMIN, 1) # comme le fait Logstash
NETTOYEUR.register("date_reference" => "2026-07-31")
