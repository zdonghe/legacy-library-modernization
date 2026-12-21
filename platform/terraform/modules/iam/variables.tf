variable "name" {
  type        = string
  description = "IAM service ID name."
}

variable "tags" {
  type    = list(string)
  default = ["project:library-modernization", "service:iam"]
}
